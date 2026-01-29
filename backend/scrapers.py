import os
import requests
import pandas as pd
import time
import ccxt
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

HL_API_URL = "https://api.hyperliquid.xyz/info"
MAX_ENTRY_RATIO = 0.01           # 진입 비중 (1%)

# Fees Configuration (Conservative Taker Fees)
BINANCE_FUTURES_FEE = 0.0005     # 0.05%
HL_PERP_FEE = 0.00035            # 0.035%
# Total roundtrip cost = (Binance Open + Binance Close) + (HL Open + HL Close)
# In arbitrage, we open/close both sides simultaneously.
TOTAL_TX_COST_PCT = (BINANCE_FUTURES_FEE + HL_PERP_FEE) * 2 * 100 # 0.17 (%)

class FundingScraper:
    def __init__(self):
        self.binance = ccxt.binance({
            'enableRateLimit': True, 
            'options': {'defaultType': 'future', 'adjustForTimeDifference': True}
        })
        self.hl = ccxt.hyperliquid({
            'enableRateLimit': True,
        })
        # API Config Storage
        self.api_config = {
            "binance_key": "",
            "binance_secret": "",
            "hl_address": "",
            "hl_wallet_address": "",
            "hl_private_key": ""
        }
        # Cache for historical data to avoid redundant API calls
        self.history_cache = {}
        self.cache_timestamp = 0
        self.cache_expiry = 3600  # Refresh history every hour

    def update_api_config(self, config: Dict):
        """Update API credentials for both exchanges."""
        self.api_config.update(config)
        
        # Update exchange keys
        if self.api_config["binance_key"] and self.api_config["binance_secret"]:
            self.binance.apiKey = self.api_config["binance_key"]
            self.binance.secret = self.api_config["binance_secret"]
            
        if self.api_config["hl_wallet_address"] and self.api_config["hl_private_key"]:
            self.hl.apiKey = self.api_config["hl_wallet_address"]  # Agent Address
            self.hl.secret = self.api_config["hl_private_key"]    # Agent Private Key
            self.hl.privateKey = self.api_config["hl_private_key"] # Some versions use this
            self.hl.walletAddress = self.api_config["hl_address"] # Main Account Address
        
        return {"status": "success", "message": "API 설정이 업데이트되었습니다."}

    def fetch_binance_funding_realtime(self) -> Dict:
        """Fetch all Binance perpetual funding rates and APY."""
        funding_map = {}
        try:
            rates = self.binance.fetch_funding_rates()
            funding_info = self.binance.fapiPublicGetFundingInfo()
            interval_map = {item['symbol'].replace('USDT', ''): int(item['fundingIntervalHours']) for item in funding_info}

            for symbol, data in rates.items():
                if symbol.endswith(':USDT'):
                    coin = symbol.split('/')[0]
                    raw_rate = float(data['fundingRate'])
                    interval_hours = interval_map.get(coin, 8)
                    times_per_day = 24 / interval_hours
                    apy = raw_rate * times_per_day * 365 * 100
                    funding_map[coin] = {
                        "apy": apy, 
                        "raw_rate": raw_rate, 
                        "interval": interval_hours,
                    }
        except Exception as e:
            print(f"Error fetching Binance realtime: {e}")
        return funding_map

    def fetch_hyperliquid_funding_realtime(self) -> Dict:
        """Fetch all Hyperliquid funding rates and APY."""
        payload = {"type": "metaAndAssetCtxs"}
        hl_map = {}
        try:
            res = requests.post(HL_API_URL, json=payload, timeout=10).json()
            universe, ctxs = res[0]['universe'], res[1]
            for i, asset_info in enumerate(universe):
                coin_name = asset_info['name']
                funding_hourly = float(ctxs[i]['funding'])
                annual_apy = funding_hourly * 24 * 365 * 100
                oi_sz = float(ctxs[i]['openInterest']) * float(ctxs[i]['oraclePx'])
                hl_map[coin_name] = {
                    "apy": annual_apy, 
                    "oi": oi_sz, 
                    "raw_hourly": funding_hourly,
                    "price": float(ctxs[i]['oraclePx']),
                    "volume24h": float(ctxs[i].get('dayNtlVlm', 0))
                }
        except Exception as e:
            print(f"Error fetching Hyperliquid realtime: {e}")
        return hl_map

    def test_binance_connection(self) -> Dict:
        """Test Binance connectivity and fetch balance."""
        if not self.binance.apiKey or not self.binance.secret:
            return {"status": "error", "message": "바이낸스 API 키가 설정되지 않았습니다."}
        try:
            balance = self.binance.fetch_balance()
            usdt_free = balance.get('USDT', {}).get('free', 0)
            return {"status": "success", "message": f"연결 성공! 잔고: {usdt_free:.2f} USDT"}
        except Exception as e:
            return {"status": "error", "message": f"연결 실패: {str(e)}"}

    def test_hyperliquid_connection(self) -> Dict:
        """Test Hyperliquid connectivity and fetch balance."""
        if not self.api_config["hl_address"]:
            return {"status": "error", "message": "HL 지갑 주소가 설정되지 않았습니다."}
        try:
            addr = self.api_config["hl_address"]
            
            # Fetch Perps clearinghouseState for withdrawable balance
            payload = {"type": "clearinghouseState", "user": addr}
            res = requests.post(HL_API_URL, json=payload, timeout=10).json()
            
            withdrawable = res.get('withdrawable', '0')
            return {"status": "success", "message": f"연결 성공! 인출 가능 잔고: {float(withdrawable):,.2f} USDC"}
        except Exception as e:
            return {"status": "error", "message": f"연결 실패: {str(e)}"}

    def execute_tiny_order_test(self, exchange: str, side: str = "buy", coin: str = "BTC") -> Dict:
        """Execute a tiny (~$90) market order."""
        try:
            side_kr = "매수" if side == "buy" else "매도"
            if exchange == "binance":
                if not self.binance.apiKey or not self.binance.secret:
                    return {"status": "error", "message": "바이낸스 API 키와 시크릿이 필요합니다."}
                
                # Use standard symbol format for USD-M Futures
                symbol = f"{coin}/USDT:USDT"
                ticker = self.binance.fetch_ticker(symbol)
                price = ticker['last']
                if not price:
                    return {"status": "error", "message": f"{coin} 가격 정보를 가져올 수 없습니다."}
                
                # Calculate amount for ~$90
                amount = 90.0 / price
                
                # Execute Market Order
                order = self.binance.create_market_order(symbol, side, amount)
                return {
                    "status": "success", 
                    "message": f"Binance {coin} {amount:.4f}개 ($90 상당) {side_kr} 주문 완료. (ID: {order['id']})"
                }
            elif exchange == "hl":
                # Check for necessary credentials for trading
                if not self.hl.apiKey or not self.hl.secret or not self.hl.walletAddress:
                    return {"status": "error", "message": "하이퍼리퀴드 메인 주소, 에이전트 주소 및 프라이빗 키가 모두 필요합니다."}
                
                symbol = f"{coin}/USDC:USDC"
                ticker = self.hl.fetch_ticker(symbol)
                price = ticker['last']
                if not price:
                    return {"status": "error", "message": f"HL {coin} 가격 정보를 가져올 수 없습니다."}
                
                # Calculate amount for ~$90
                amount = 90.0 / price
                
                # Execute Market Order (HL requires price for slippage calculation)
                order = self.hl.create_market_order(symbol, side, amount, price)
                return {
                    "status": "success", 
                    "message": f"Hyperliquid {coin} {amount:.4f}개 ($90 상당) {side_kr} 주문 완료. (ID: {order['id']})"
                }
        except Exception as e:
            return {"status": "error", "message": f"주문 테스트 실패: {str(e)}"}

    def close_all_positions(self, exchange: str) -> Dict:
        """Close all open positions on the specified exchange."""
        closed_coins = []
        try:
            if exchange == "binance":
                if not self.binance.apiKey: return {"status": "error", "message": "API 키가 없습니다."}
                positions = self.binance.fetch_positions()
                for pos in positions:
                    if pos and 'info' in pos:
                        amt = float(pos['info'].get('positionAmt', 0))
                    else:
                        amt = float(pos.get('contracts', 0) or 0)
                        
                    if amt != 0:
                        symbol = pos['symbol'] # e.g. BTC/USDT:USDT
                        side = 'sell' if amt > 0 else 'buy'
                        self.binance.create_market_order(symbol, side, abs(amt))
                        closed_coins.append(symbol.split('/')[0])
            
            elif exchange == "hl":
                if not self.api_config["hl_address"]: return {"status": "error", "message": "HL 주소가 없습니다."}
                # Use HL API to find positions
                addr = self.api_config["hl_address"]
                payload = {"type": "clearinghouseState", "user": addr}
                res = requests.post(HL_API_URL, json=payload, timeout=10).json()
                asset_positions = res.get('assetPositions', [])
                
                for pos_item in asset_positions:
                    p = pos_item.get('position', {})
                    amt = float(p.get('szi', 0))
                    if amt != 0:
                        coin = p.get('coin')
                        symbol = f"{coin}/USDC:USDC"
                        side = 'sell' if amt > 0 else 'buy'
                        # HL market close needs latest price
                        ticker = self.hl.fetch_ticker(symbol)
                        self.hl.create_market_order(symbol, side, abs(amt), ticker['last'])
                        closed_coins.append(coin)
            
            if not closed_coins:
                return {"status": "success", "message": f"{exchange.upper()}에 청산할 포지션이 없습니다."}
            
            return {
                "status": "success", 
                "message": f"{exchange.upper()} 전체 청산 완료: {', '.join(closed_coins)}"
            }
        except Exception as e:
            return {"status": "error", "message": f"전체 청산 중 오류: {str(e)}"}

    def close_coin_positions(self, coin: str) -> Dict:
        """Close positions for a specific coin on both exchanges."""
        results = {"hl": "idle", "binance": "idle"}
        try:
            # 1. Binance Close
            try:
                symbol = f"{coin}/USDT:USDT"
                # 단일 조회보다 안정적인 리스트 조회 방식 사용
                positions = self.binance.fetch_positions([symbol])
                pos = positions[0] if positions else None
                
                # print(f"DEBUG: fetch_positions({symbol}) -> {pos}")
                
                amt = 0
                if pos:
                    if 'info' in pos:
                        amt = float(pos['info'].get('positionAmt', 0))
                    else:
                        amt = float(pos.get('contracts', 0) or 0)
                        # contracts가 양수인데 방향이 숏인 경우를 대비해 side 체크 (안전장치)
                        if pos.get('side') == 'short' and amt > 0:
                            amt = -amt
                
                if amt != 0:
                    side = 'sell' if amt > 0 else 'buy'
                    order = self.binance.create_market_order(symbol, side, abs(amt))
                    results["binance"] = f"success({side} {abs(amt)})"
                else:
                    results["binance"] = "no_position"
            except Exception as e:
                results["binance"] = f"error: {str(e)}"

            # 2. HL Close
            try:
                addr = self.api_config["hl_address"]
                payload = {"type": "clearinghouseState", "user": addr}
                res = requests.post(HL_API_URL, json=payload, timeout=10).json()
                asset_positions = res.get('assetPositions', [])
                found_hl = False
                for pos_item in asset_positions:
                    p = pos_item.get('position', {})
                    if p.get('coin') == coin:
                        amt = float(p.get('szi', 0))
                        if amt != 0:
                            symbol = f"{coin}/USDC:USDC"
                            side = 'sell' if amt > 0 else 'buy'
                            ticker = self.hl.fetch_ticker(symbol)
                            self.hl.create_market_order(symbol, side, abs(amt), ticker['last'])
                            results["hl"] = "success"
                        found_hl = True
                        break
                if not found_hl:
                    results["hl"] = "no_position"
            except Exception as e:
                results["hl"] = f"error: {str(e)}"
            
            return results
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def get_binance_history_metrics(self, coin: str, interval_hours: int) -> Dict[str, Dict]:
        """Fetch 7 days of history and calculate 8H, 1D, 7D averages."""
        try:
            symbol = f"{coin}/USDT:USDT"
            # 7 days worth of points + buffer
            points_per_day = 24 / interval_hours
            limit = int(points_per_day * 7) + 5
            history = self.binance.fetch_funding_rate_history(symbol, limit=limit)
            if not history: return {}

            rates = [x['fundingRate'] for x in history]
            
            # Subsets
            rates_8h = rates[-max(1, int(8/interval_hours)):]
            rates_1d = rates[-max(1, int(points_per_day)):]
            rates_7d = rates
            
            def calc_metrics(r_list):
                total_raw = sum(r_list)
                avg = total_raw / len(r_list)
                apy = avg * points_per_day * 365 * 100
                return {"raw": total_raw, "apy": round(apy, 1)}

            return {
                "8h": calc_metrics(rates_8h),
                "1d": calc_metrics(rates_1d),
                "7d": calc_metrics(rates_7d)
            }
        except Exception:
            return {}

    def get_hyperliquid_history_metrics(self, coin: str) -> Dict[str, Dict]:
        """Fetch 7 days of history and calculate 8H, 1D, 7D averages."""
        try:
            start_time = int((datetime.now() - timedelta(days=7)).timestamp() * 1000)
            payload = {"type": "fundingHistory", "coin": coin, "startTime": start_time}
            res = requests.post(HL_API_URL, json=payload, timeout=10).json()
            if not res: return {}

            rates = [float(x['fundingRate']) for x in res]
            
            # HL is always 1h interval
            rates_8h = rates[-8:]
            rates_1d = rates[-24:]
            rates_7d = rates
            
            def calc_metrics(r_list):
                total_raw = sum(r_list)
                avg = total_raw / len(r_list)
                apy = avg * 24 * 365 * 100
                return {"raw": total_raw, "apy": round(apy, 1)}

            return {
                "8h": calc_metrics(rates_8h),
                "1d": calc_metrics(rates_1d),
                "7d": calc_metrics(rates_7d)
            }
        except Exception:
            return {}

    def get_normalized_data(self, limit: int = 40, min_liquidity: float = 100000) -> List[Dict]:
        """Combine data from both exchanges with all period metrics."""
        bn_data = self.fetch_binance_funding_realtime()
        hl_data = self.fetch_hyperliquid_funding_realtime()
        
        arb_list = []

        for coin, hl_info in hl_data.items():
            if coin in bn_data:
                # Current metrics (Gross APY)
                hl_apy = hl_info['apy']
                bn_apy = bn_data[coin]['apy']
                
                # Net APY (Deducting total roundtrip transaction costs)
                gap_now_net = abs(hl_apy - bn_apy) - TOTAL_TX_COST_PCT

                hl_oi = hl_info['oi']
                entry_capacity = hl_oi * MAX_ENTRY_RATIO

                if hl_oi < min_liquidity:
                    continue

                # Current raw metrics (hourly)
                bn_1h_raw = bn_data[coin]['raw_rate'] / bn_data[coin]['interval']
                hl_1h_raw = hl_info['raw_hourly']
                
                # Determine strategy
                strategy = "🟢HL롱+🔴Bin숏" if (hl_apy - bn_apy) > (bn_apy - hl_apy) else "🔴HL숏+🟢Bin롱"

                arb_list.append({
                    "token": coin,
                    "gap_now": gap_now_net,
                    "gap_now_raw": abs(hl_1h_raw - bn_1h_raw),
                    "entry_capacity": entry_capacity,
                    "hl_apy": hl_apy,
                    "bin_apy": bn_apy,
                    "hl_raw": hl_1h_raw,
                    "bin_raw": bn_1h_raw,
                    "recommendation": strategy,
                    "bin_interval": bn_data[coin]['interval'],
                    "hl_vol": hl_info['volume24h'],
                })

        if not arb_list:
            return []

        # Sort and take top candidates
        arb_list.sort(key=lambda x: x['gap_now'], reverse=True)
        candidates = arb_list[:limit]

        # Cache management
        current_time = time.time()
        if current_time - self.cache_timestamp > self.cache_expiry:
            self.history_cache = {}
            self.cache_timestamp = current_time

        # Fetch consolidation metrics
        results = []
        for i, item in enumerate(candidates):
            coin = item['token']
            # 상위 15개에 대해서만 히스토리 페칭 (네트워크 병목 방지)
            if i < 15 and coin not in self.history_cache:
                try:
                    bn_metrics = self.get_binance_history_metrics(coin, item['bin_interval'])
                    hl_metrics = self.get_hyperliquid_history_metrics(coin)
                    
                    if not bn_metrics or not hl_metrics:
                        self.history_cache[coin] = None
                    else:
                        periods = ["8h", "1d", "7d"]
                        final_metrics = {}
                        for p in periods:
                            if "HL롱" in item['recommendation']:
                                gross_apy_diff = hl_metrics[p]["apy"] - bn_metrics[p]["apy"]
                                final_metrics[f"gap_{p}_raw"] = hl_metrics[p]["raw"] - bn_metrics[p]["raw"]
                            else:
                                gross_apy_diff = bn_metrics[p]["apy"] - hl_metrics[p]["apy"]
                                final_metrics[f"gap_{p}_raw"] = bn_metrics[p]["raw"] - hl_metrics[p]["raw"]
                            
                            final_metrics[f"gap_{p}_apy"] = gross_apy_diff - TOTAL_TX_COST_PCT
                        self.history_cache[coin] = final_metrics
                except Exception:
                    self.history_cache[coin] = None

            metrics = self.history_cache.get(coin)
            if metrics:
                item.update(metrics)
            
            results.append(item)

        return results
