import ccxt
import requests
from datetime import datetime, timedelta
import pandas as pd

def test_check_accuracy(coin='JTO'):
    binance = ccxt.binance({'options': {'defaultType': 'future'}})
    hl_url = "https://api.hyperliquid.xyz/info"
    
    # Check Binance History for 8h vs 1d
    symbol = f"{coin}/USDT:USDT"
    
    # 8h logic
    bn_8h_history = binance.fetch_funding_rate_history(symbol, limit=2)
    bn_1d_history = binance.fetch_funding_rate_history(symbol, limit=3) # Assuming 8h interval
    
    print(f"--- Binance {coin} History ---")
    print(f"8h History: {[x['fundingRate'] for x in bn_8h_history]}")
    print(f"1d History: {[x['fundingRate'] for x in bn_1d_history]}")
    
    # Check HL History
    start_8h = int((datetime.now() - timedelta(hours=8)).timestamp() * 1000)
    start_1d = int((datetime.now() - timedelta(hours=24)).timestamp() * 1000)
    
    payload_8h = {"type": "fundingHistory", "coin": coin, "startTime": start_8h}
    payload_1d = {"type": "fundingHistory", "coin": coin, "startTime": start_1d}
    
    hl_8h_res = requests.post(hl_url, json=payload_8h).json()
    hl_1d_res = requests.post(hl_url, json=payload_1d).json()
    
    print(f"\n--- Hyperliquid {coin} History ---")
    print(f"8h History Count: {len(hl_8h_res)}")
    print(f"8h Rates (first 3): {[float(x['fundingRate']) for x in hl_8h_res[:3]]}")
    print(f"1d History Count: {len(hl_1d_res)}")
    print(f"1d Rates (first 3): {[float(x['fundingRate']) for x in hl_1d_res[:3]]}")

    # Check APY Logic
    # Assume 8h interval for Binance JTO
    interval = 8
    points_per_day = 24 / interval
    
    bn_8h_avg = sum([x['fundingRate'] for x in bn_8h_history]) / len(bn_8h_history)
    bn_1d_avg = sum([x['fundingRate'] for x in bn_1d_history]) / len(bn_1d_history)
    
    print(f"\n--- Calc APY ---")
    print(f"BN 8h APY: {bn_8h_avg * points_per_day * 365 * 100:.2f}%")
    print(f"BN 1d APY: {bn_1d_avg * points_per_day * 365 * 100:.2f}%")

if __name__ == "__main__":
    test_check_accuracy()
