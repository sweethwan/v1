from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from scrapers import FundingScraper
from strategy import StrategyEngine
from typing import Optional, List, Dict
import uvicorn
import time
import asyncio

app = FastAPI(title="Funding Rate Arbitrage Dashboard API")

# Enable CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

scraper = FundingScraper()
engine = StrategyEngine(scraper)

@app.on_event("startup")
async def startup_event():
    # 서버 시작 시 모니터링 루프를 백그라운드에서 실행
    if not engine._running:
        asyncio.create_task(engine.monitor_loop())

@app.get("/api/funding-data")
async def get_funding_data(limit: int = 40, min_liquidity: float = 100000):
    """Endpoint to get consolidated funding data for all periods."""
    data = scraper.get_normalized_data(limit=limit, min_liquidity=min_liquidity)
    return data

@app.post("/api/config")
async def update_config(config: dict):
    """Update API keys."""
    res = scraper.update_api_config(config)
    engine.log_event("System-Config", "API Configuration Updated", "warning")
    return res

@app.get("/api/test-connection")
async def test_connection(exchange: str):
    """Test connectivity to exchanges."""
    if exchange == "binance":
        return scraper.test_binance_connection()
    return scraper.test_hyperliquid_connection()

@app.post("/api/test-order")
async def test_order(exchange: str, side: str = "buy", coin: str = "BTC"):
    """Execute a tiny test order."""
    return scraper.execute_tiny_order_test(exchange, side, coin)

@app.post("/api/close-all")
async def close_all(exchange: str):
    """Close all positions on the specified exchange."""
    try:
        results = engine.scraper.close_all_positions(exchange)
        
        # 메시지 개선: BN:N/A 같은 형식 대신 실제 반환된 메시지 사용
        # results['message']가 이미 한글로 잘 포맷팅되어 있음 ("... 전체 청산 완료" or "... 청산할 포지션이 없습니다")
        log_msg = results.get('message', str(results))
        
        # 엔진 로그에 기록 (파일 저장용)
        engine.log_event("Global-Close", log_msg, "warning")
        
        return {"status": "success", "results": results}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/health")
async def health_check():
    return {"status": "healthy"}

@app.post("/api/strategy/add")
async def add_strategy(coin: str, side: str, recommendation: str):
    return engine.add_to_pool(coin, side, recommendation)

@app.post("/api/test-log-save")
async def test_log_save():
    """Manually trigger a log save event for testing."""
    try:
        engine.log_event("Manual-Test", "User requested manual log save verification.", "info")
        return {"status": "success", "message": "Manual log save triggered."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/strategy/pool")
async def get_strategy_pool():
    return engine.strategy_pool

@app.get("/api/strategy/logs")
async def get_strategy_logs():
    """Get system event logs (autoclose events, etc.)"""
    return engine.event_logs

@app.post("/api/strategy/update-config")
async def update_strategy_config(coin: str, config: Dict):
    return engine.update_config(coin, config)

@app.post("/api/strategy/remove")
async def remove_strategy(coin: str):
    return engine.remove_from_pool(coin)

@app.get("/api/strategy/total-equity")
async def get_total_equity():
    equity, details = await engine.get_total_equity()
    return {"total": equity, "details": details}

@app.post("/api/strategy/toggle")
async def toggle_strategy(coin: str, action: str):
    # action: 'start' or 'stop'
    if coin not in engine.strategy_pool:
        return {"status": "error", "message": "Strategy not found"}
    
    if action == "start":
        try:
            # 1. 자산 조회 및 주문 금액 계산 (델타 뉴트럴 정밀 계산)
            total_equity, details = await engine.get_total_equity()
            config = engine.strategy_pool[coin]["config"]
            weight = config.get("position_weight_pct", 10.0)
            
            # 각 거래소 자산별 비중 계산 후 작은 쪽 선택
            bn_equity = details.get("binance", 0)
            hl_equity = details.get("hl", 0)
            bn_target = bn_equity * (weight / 100.0)
            hl_target = hl_equity * (weight / 100.0)
            
            amount_per_side = min(bn_target, hl_target)
            
            # 2. 주문 실행 (한 쪽당 진입 금액 전달)
            side = engine.strategy_pool[coin]["side"]
            order_results = await engine.execute_order(coin, amount_per_side, side)
            
            # 3. 메시지 구성
            status_msg = f"자산(BN:${bn_equity:,.0f}/HL:${hl_equity:,.0f}) 중 비중 {weight}% 적용: 양쪽 ${amount_per_side:,.2f} 진입 시도: "
            hl_s = "성공" if order_results["hl"]["status"] == "success" else f"실패({order_results['hl'].get('message', 'Unknown Error')})"
            bn_s = "성공" if order_results["binance"]["status"] == "success" else f"실패({order_results['binance'].get('message', 'Unknown Error')})"
            
            status_msg += f"[HL] {hl_s}, [BN] {bn_s}"
            
            # 엔진 로그에 기록 (파일 저장용)
            log_tag = "Manual-Start" if action == "start" else "Manual-Stop"
            engine.log_event(log_tag, f"{coin} {status_msg}", "info" if "성공" in status_msg else "error")

            if order_results["hl"]["status"] == "success" and order_results["binance"]["status"] == "success":
                engine.strategy_pool[coin]["is_running"] = True
                engine.strategy_pool[coin]["stats"]["start_time"] = time.time()
                engine.strategy_pool[coin]["stats"]["amount"] = amount_per_side # 진입 금액 기록
                return {"status": "success", "message": status_msg}
            else:
                return {"status": "error", "message": status_msg}
                
        except Exception as e:
            err_msg = f"{coin} 가동 시도 중 오류 발생: {str(e)}"
            engine.log_event("Manual-Start", err_msg, "error")
            return {"status": "error", "message": err_msg}
    else:
        try:
            # 1. 포지션 청산 시도
            res = scraper.close_coin_positions(coin)
            # 상태 메시지 한글화
            hl_s = "성공" if res["hl"] == "success" else ("포지션 없음" if res["hl"] == "no_position" else f"실패({res['hl']})")
            bn_s = "성공" if res["binance"] == "success" else ("포지션 없음" if res["binance"] == "no_position" else f"실패({res['binance']})")
            
            msg = f"{coin} 전략 중지 및 자동 청산: [HL] {hl_s}, [BN] {bn_s}"
            
            # 엔진 로그에 기록 (파일 저장용)
            engine.log_event("Manual-Stop", msg, "info" if "성공" in msg else "warning")
            
            # 2. 상태 업데이트
            engine.strategy_pool[coin]["is_running"] = False
            return {"status": "success", "message": msg}
        except Exception as e:
            err_msg = f"{coin} 중지 중 청산 오류: {str(e)}"
            engine.log_event("Manual-Stop", err_msg, "error")
            engine.strategy_pool[coin]["is_running"] = False
            return {"status": "error", "message": err_msg}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
