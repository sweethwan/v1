import logging
import asyncio
from decimal import Decimal
from typing import Dict, List, Optional
import ccxt
import time
import os
import logging
import logging.handlers
from datetime import datetime, timedelta

logger = logging.getLogger("strategy_engine")

class StrategyEngine:
    def __init__(self, scraper):
        self.scraper = scraper
        self.active_strategies = {}  # {coin: {config, status, pnl_info}}
        self.strategy_pool = {}      # {coin: {config, is_running}}
        self.event_logs = []         # [{time, tag, msg, type}]
        self._running = False
        
        # 로그 파일 저장 경로 설정 (절대 경로 보장)
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.log_dir = os.path.join(base_dir, "logs")
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)
            
        # 파일 핸들러 설정 (표준 logging 활용)
        self.file_logger = logging.getLogger("strategy_file")
        self.file_logger.setLevel(logging.INFO)
        
        # 이미 핸들러가 설정되어 있는지 확인 (리로드 시 중복 방지)
        if not self.file_logger.handlers:
            date_str = datetime.now().strftime("%Y-%m-%d")
            log_file = os.path.join(self.log_dir, f"{date_str}.txt")
            
            # TimedRotatingFileHandler: 일별 로테이션, 7일 보관
            handler = logging.handlers.TimedRotatingFileHandler(
                log_file, when="midnight", interval=1, backupCount=7, encoding="utf-8"
            )
            formatter = logging.Formatter('[%(asctime)s] [%(name_tag)s] (%(level_tag)s) %(message)s', datefmt='%H:%M:%S')
            handler.setFormatter(formatter)
            self.file_logger.addHandler(handler)
        
        # 시작 시 로그 정리
        self.cleanup_logs()
        
        # 초기 로그 강제 발생 (파일 생성 확인용)
        self.log_event("System", "Strategy Engine Started - Log Session Initialized")

    def log_event(self, tag: str, msg: str, log_type: str = "info"):
        """시스템 이벤트를 자체 로그 및 파일에 기록합니다."""
        now_time = time.strftime("%H:%M:%S", time.localtime())
        event = {
            "id": int(time.time() * 1000),
            "time": now_time,
            "tag": tag,
            "msg": msg,
            "type": log_type
        }
        self.event_logs = ([event] + self.event_logs)[:100] # 최신 100개 유지
        
        # 콘솔 출력 (기존 로거)
        logger.info(f"[{tag}] {msg}")
        
        # 파일 저장 (표준 파일 로거 활용)
        extra = {'name_tag': tag, 'level_tag': log_type.upper()}
        try:
            self.file_logger.info(msg, extra=extra)
        except Exception as e:
            print(f"FAILED TO WRITE TO FILE LOG: {e}")

    def save_log_to_file(self, event: Dict):
        """이벤트를 일별 텍스트 파일에 저장합니다."""
        file_path = "unknown"
        try:
            date_str = datetime.now().strftime("%Y-%m-%d")
            file_path = os.path.join(self.log_dir, f"{date_str}.txt")
            
            log_line = f"[{event['time']}] [{event['tag']}] ({event['type'].upper()}) {event['msg']}\n"
            
            # 콘솔에 즉시 출력 (에이전트 확인용)
            print(f">>> FILE_LOG: {log_line.strip()}")
            
            with open(file_path, "a", encoding="utf-8-sig") as f:
                f.write(log_line)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except:
                    pass
        except Exception as e:
            err_msg = f"CRITICAL: Failed to save log to file {file_path}: {e}"
            print(err_msg)
            logger.error(err_msg)

    def cleanup_logs(self):
        """익명화된 로그 파일이 아닌 이전 버전의 로그 파일을 정리합니다."""
        try:
            cutoff_date = datetime.now() - timedelta(days=7)
            if not os.path.exists(self.log_dir):
                return
            
            files = os.listdir(self.log_dir)
            for file in files:
                if not file.endswith(".txt"):
                    continue
                try:
                    file_date_str = file.split('.')[0]
                    file_date = datetime.strptime(file_date_str, "%Y-%m-%d")
                    
                    if file_date < cutoff_date:
                        os.remove(os.path.join(self.log_dir, file))
                        logger.info(f"Deleted old log file: {file}")
                except:
                    continue
        except Exception as e:
            logger.error(f"Error during log cleanup: {e}")

    async def get_total_equity(self):
        """바이낸스와 하이퍼리퀴드의 총 자산(Total Equity)을 측정합니다."""
        total_usd = 0.0
        details = {"binance": 0.0, "hl": 0.0}
        
        try:
            # 1. Binance Total Equity (USD-M Futures)
            if self.scraper.binance.apiKey:
                bn_balance = self.scraper.binance.fetch_balance()
                details["binance"] = float(bn_balance['total'].get('USDT', 0))
            
            # 2. Hyperliquid Total Equity (Main Account Address)
            # scrapers.py의 로직 차용 (조회용 주소 사용)
            addr = self.scraper.api_config["hl_address"]
            if addr:
                import requests
                HL_API_URL = "https://api.hyperliquid.xyz/info"
                payload = {"type": "clearinghouseState", "user": addr}
                res = requests.post(HL_API_URL, json=payload, timeout=10).json()
                margin_s = res.get('marginSummary', {})
                details["hl"] = float(margin_s.get('accountValue', 0))
                
            total_usd = details["binance"] + details["hl"]
        except Exception as e:
            logger.error(f"Error calculating total equity: {e}")
            
        return total_usd, details

    def add_to_pool(self, coin: str, side: str, recommendation: str):
        """전략 풀에 새로운 종목을 추가합니다."""
        if coin in self.strategy_pool:
            return {"status": "error", "message": f"{coin}은 이미 풀에 존재합니다."}
        
        # Default Config based on Hummingbot script
        self.strategy_pool[coin] = {
            "coin": coin,
            "side": side,  # 'buy' means Long HL / Short BN
            "recommendation": recommendation,
            "is_running": False,
            "config": {
                "leverage": 1,
                "position_weight_pct": 10.0,  # 전체 자산의 10%
                "take_profit_pct": 1.0,
                "min_funding_diff": 0.001,
                "stop_loss_diff": -0.001,
                "trade_profitability_check": False,
                "auto_restart": False,
                "restart_min_gap": 0.005
            },
            "stats": {
                "entry_price_bn": 0,
                "entry_price_hl": 0,
                "amount": 0,
                "start_time": None,
                "accumulated_funding": 0
            }
        }
        
        self.log_event("Manual-Add", f"New strategy added: {coin} ({side}, {recommendation})", "info")
        return {"status": "success", "message": f"{coin} 전략이 풀에 추가되었습니다."}

    def update_config(self, coin: str, new_config: Dict):
        if coin in self.strategy_pool:
            old_config = self.strategy_pool[coin]["config"].copy()
            self.strategy_pool[coin]["config"].update(new_config)
            
            # 변경된 설정만 추적하여 로깅
            changes = []
            for k, v in new_config.items():
                if str(old_config.get(k)) != str(v):
                    changes.append(f"{k}: {old_config.get(k)}->{v}")
            
            if changes:
                self.log_event("Manual-Update", f"{coin} Config Updated: {', '.join(changes)}", "info")
                
            return {"status": "success"}
        return {"status": "error", "message": "Strategy not found"}

    async def execute_order(self, coin: str, amount_usd: float, side: str):
        """양 거래소에 동시에 주문을 실행하며 레버리지를 적용합니다."""
        config = self.strategy_pool[coin]["config"]
        leverage = float(config.get("leverage", 1))
        
        # 레버리지 적용된 개별 거래소 주문 금액 (델타 뉴트럴 입력을 그대로 사용)
        single_side_order_usd = amount_usd * leverage
        
        hl_side = 'buy' if side == 'buy' else 'sell'
        bn_side = 'sell' if side == 'buy' else 'buy'
        
        results = {"hl": {"status": "idle"}, "binance": {"status": "idle"}}
        
        try:
            # 설정된 레버리지 수치 거래소에 적용 (BN/HL)
            try:
                self.scraper.binance.set_leverage(int(leverage), f"{coin}/USDT:USDT")
            except Exception as e:
                logger.warning(f"Binance set_leverage failed: {e}")

            # 1. HL Order
            hl_symbol = f"{coin}/USDC:USDC"
            hl_ticker = self.scraper.hl.fetch_ticker(hl_symbol)
            hl_price = hl_ticker['last']
            hl_amount = single_side_order_usd / hl_price
            
            # 2. BN Order
            bn_symbol = f"{coin}/USDT:USDT"
            bn_ticker = self.scraper.binance.fetch_ticker(bn_symbol)
            bn_price = bn_ticker['last']
            bn_amount = single_side_order_usd / bn_price

            # HL 주문 실행
            try:
                order_hl = self.scraper.hl.create_market_order(hl_symbol, hl_side, hl_amount, hl_price)
                results["hl"] = {"status": "success", "id": order_hl.get('id'), "price": hl_price}
                self.strategy_pool[coin]["stats"]["entry_price_hl"] = hl_price
                logger.info(f"HL Order Success: {order_hl.get('id')} at {hl_price} (Lev: {leverage}x)")
            except Exception as e:
                results["hl"] = {"status": "error", "message": str(e)}
                logger.error(f"HL Order Failed: {e}")

            # BN 주문 실행
            try:
                order_bn = self.scraper.binance.create_market_order(bn_symbol, bn_side, bn_amount)
                results["binance"] = {"status": "success", "id": order_bn.get('id'), "price": bn_price}
                self.strategy_pool[coin]["stats"]["entry_price_bn"] = bn_price
                logger.info(f"BN Order Success: {order_bn.get('id')} at {bn_price} (Lev: {leverage}x)")
            except Exception as e:
                results["binance"] = {"status": "error", "message": str(e)}
                logger.error(f"BN Order Failed: {e}")

            return results

        except Exception as e:
            logger.error(f"Critical Error in execute_order: {e}")
            raise e

    async def monitor_loop(self):
        """5초마다 활성 전략을 감시하며 TP/펀딩피 역전 시 자동 청산합니다."""
        self._running = True
        logger.info("Monitoring Loop Started (5s interval)")
        
        while self._running:
            try:
                # 활성 전략 복사 (반복 중 변경 대비)
                active_coins = [c for c, v in self.strategy_pool.items() if v["is_running"]]
                
                if active_coins:
                    # 실시간 펀딩 데이터 업데이트
                    funding_data = self.scraper.get_normalized_data(limit=100)
                    funding_map = {item['token']: item for item in funding_data}
                    
                    for coin in active_coins:
                        strat = self.strategy_pool[coin]
                        config = strat["config"]
                        stats = strat["stats"]
                        
                        # 1. 수익률(PnL) 체크
                        try:
                            # 현재가 조회
                            hl_ticker = self.scraper.hl.fetch_ticker(f"{coin}/USDC:USDC")
                            bn_ticker = self.scraper.binance.fetch_ticker(f"{coin}/USDT:USDT")
                            curr_hl = hl_ticker['last']
                            curr_bn = bn_ticker['last']
                            
                            entry_hl = stats["entry_price_hl"]
                            entry_bn = stats["entry_price_bn"]
                            
                            if entry_hl > 0 and entry_bn > 0:
                                # HL 수익률 (Long: (C-E)/E, Short: (E-C)/E)
                                hl_pnl = (curr_hl - entry_hl) / entry_hl if strat["side"] == "buy" else (entry_hl - curr_hl) / entry_hl
                                # BN 수익률 (Long: (C-E)/E, Short: (E-C)/E) - BN은 HL과 반대 포지션
                                bn_pnl = (entry_bn - curr_bn) / entry_bn if strat["side"] == "buy" else (curr_bn - entry_bn) / entry_bn
                                
                                total_pnl_pct = (hl_pnl + bn_pnl) * 100
                                
                                # 익절 체크
                                if total_pnl_pct >= config["take_profit_pct"]:
                                    logger.info(f"AUTO-CLOSE [{coin}]: Take Profit Reached ({total_pnl_pct:.2f}%)")
                                    await self.auto_close_strategy(coin, f"익절 도달 ({total_pnl_pct:.2f}%)")
                                    continue
                        except Exception as e:
                            logger.error(f"Error checking PnL for {coin}: {e}")

                        # 2. 펀딩피 역전 체크
                        if coin in funding_map:
                            # 펀딩비 차이를 퍼센트(%) 단위로 변환하여 비교 (UI 입력값과 매칭)
                            curr_gap_pct = funding_map[coin]["gap_now_raw"] * 100
                            min_gap_pct = config["min_funding_diff"]
                            
                            if curr_gap_pct < min_gap_pct:
                                logger.info(f"AUTO-CLOSE [{coin}]: Funding Gap Reversed/Too Low ({curr_gap_pct:.4f}% < {min_gap_pct:.4f}%)")
                                await self.auto_close_strategy(coin, f"펀딩피 역전/축소 ({curr_gap_pct:.4f}%)")
                                continue

                # 3. 자동 재시작 감시 (정지된 전략 대상)
                inactive_auto_restart = [c for c, v in self.strategy_pool.items() if not v["is_running"] and v["config"].get("auto_restart")]
                if inactive_auto_restart:
                    funding_data = self.scraper.get_normalized_data(limit=100)
                    funding_map = {item['token']: item for item in funding_data}

                    for coin in inactive_auto_restart:
                        if coin in funding_map:
                            curr_gap_pct = funding_map[coin]["gap_now_raw"] * 100
                            target_gap_pct = self.strategy_pool[coin]["config"].get("restart_min_gap", 0.005)

                            if curr_gap_pct >= target_gap_pct:
                                logger.info(f"AUTO-RESTART [{coin}]: Target Gap Reached ({curr_gap_pct:.4f}% >= {target_gap_pct:.4f}%)")
                                asyncio.create_task(self.execute_auto_restart(coin, curr_gap_pct))

                await asyncio.sleep(5)
            except Exception as e:
                logger.error(f"Error in monitor_loop: {e}")
                await asyncio.sleep(5)

    async def auto_close_strategy(self, coin: str, reason: str):
        """자동 감시에 의해 전략을 중지하고 청산합니다."""
        try:
            # 포지션 청산 실행 및 결과 수집
            close_results = self.scraper.close_coin_positions(coin)
            self.strategy_pool[coin]["is_running"] = False
            
            # 결과 요약 (BN: success/error, HL: success/error)
            bn_res = close_results.get("binance", "unknown")
            hl_res = close_results.get("hl", "unknown")
            summary = f"BN:{bn_res}, HL:{hl_res}"
            
            # 시스템 로그 기록
            self.log_event("Auto-Close", f"{coin} 자동 청산: {reason} ({summary})", "warning")
            logger.warning(f"Strategy [{coin}] Autoclosed: {reason} - {summary}")
        except Exception as e:
            logger.error(f"Failed to auto-close {coin}: {e}")
            self.log_event("Auto-Close", f"{coin} 자동 청산 실패: {str(e)}", "error")

    async def execute_auto_restart(self, coin: str, current_gap: float):
        """조건 충족 시 전략을 자동으로 재시작합니다."""
        try:
            # 1. 자산 조회 및 주문 금액 계산 (main.py의 로직과 동기화)
            total_equity, details = await self.get_total_equity()
            config = self.strategy_pool[coin]["config"]
            weight = config.get("position_weight_pct", 10.0)
            
            bn_equity = details.get("binance", 0)
            hl_equity = details.get("hl", 0)
            bn_target = bn_equity * (weight / 100.0)
            hl_target = hl_equity * (weight / 100.0)
            
            amount_per_side = min(bn_target, hl_target)
            
            if amount_per_side < 10:  # 최소 주문 금액 안전 장치
                logger.warning(f"Auto-Restart skipped for {coin}: Insufficient balance (${amount_per_side:.2f})")
                return

            # 2. 주문 실행
            side = self.strategy_pool[coin]["side"]
            order_results = await self.execute_order(coin, amount_per_side, side)
            
            if order_results["hl"]["status"] == "success" and order_results["binance"]["status"] == "success":
                self.strategy_pool[coin]["is_running"] = True
                self.strategy_pool[coin]["stats"]["start_time"] = time.time()
                self.strategy_pool[coin]["stats"]["amount"] = amount_per_side
                
                self.log_event("Auto-Restart", f"{coin} 자동 재진입 성공 (Gap: {current_gap:.4f}%, Side: ${amount_per_side:,.2f})", "success")
                logger.info(f"Strategy [{coin}] Auto-Restart Success at Gap {current_gap:.4f}%")
            else:
                self.log_event("Auto-Restart", f"{coin} 자동 재진입 일부 실패 (BN:{order_results['binance']['status']}, HL:{order_results['hl']['status']})", "error")
        except Exception as e:
            logger.error(f"Critical error in execute_auto_restart for {coin}: {e}")
            self.log_event("Auto-Restart", f"{coin} 자동 재진입 에러: {str(e)}", "error")

    def remove_from_pool(self, coin: str):
        if coin in self.strategy_pool:
            if self.strategy_pool[coin]["is_running"]:
                return {"status": "error", "message": "실행 중인 전략은 삭제할 수 없습니다. 먼저 중지해주세요."}
            del self.strategy_pool[coin]
            
            self.log_event("Manual-Delete", f"Strategy removed: {coin}", "warning")
            return {"status": "success"}
        return {"status": "error", "message": "Strategy not found"}
