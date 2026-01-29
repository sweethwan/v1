import React, { useState, useEffect } from 'react';
import axios from 'axios';
import {
    RefreshCw, TrendingUp, TrendingDown, Info, Activity, ShieldCheck, Clock, Settings, Database,
    BarChart3, Key, Wallet, Zap, CheckCircle2, XCircle, ChevronRight, Terminal
} from 'lucide-react';

const Dashboard = () => {
    const [data, setData] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [lastUpdated, setLastUpdated] = useState(null);
    const [showSettings, setShowSettings] = useState(false);

    // Settings State 
    const [limit, setLimit] = useState(() => Number(localStorage.getItem('hunter_limit')) || 40);
    const [minLiquidity, setMinLiquidity] = useState(() => Number(localStorage.getItem('hunter_min_liq')) || 100000);
    const [hideNegative, setHideNegative] = useState(() => localStorage.getItem('hunter_hide_neg') === 'true');

    // API Configuration with Persistence
    const [apiConfig, setApiConfig] = useState(() => {
        const saved = localStorage.getItem('hunter_api_config');
        return saved ? JSON.parse(saved) : {
            binance_key: '',
            binance_secret: '',
            hl_address: '',
            hl_wallet_address: '',
            hl_private_key: ''
        };
    });

    // Connection Status Tracking
    const [connStatus, setConnStatus] = useState({
        binance: 'idle', // 'idle', 'loading', 'success', 'error'
        hl: 'idle'
    });

    // Test Results
    const [isTesting, setIsTesting] = useState(false);

    // Sorting State
    const [sortKey, setSortKey] = useState('gap_now');
    const [sortOrder, setSortOrder] = useState('desc');

    // Test Selection State
    const [testCoin, setTestCoin] = useState('BTC');
    const majorCoins = ['BTC', 'ETH', 'SOL', 'BNB', 'XRP', 'DOGE', 'HYPE'];

    // Strategy Pool State
    const [strategyPool, setStrategyPool] = useState({});
    const [totalEquity, setTotalEquity] = useState({ total: 0, details: { binance: 0, hl: 0 } });
    const [editingCoin, setEditingCoin] = useState(null);
    const [strategyLogs, setStrategyLogs] = useState([]);

    const fetchStrategyPool = async () => {
        try {
            const res = await axios.get('http://localhost:8001/api/strategy/pool');
            setStrategyPool(res.data);
            const equityRes = await axios.get('http://localhost:8001/api/strategy/total-equity');
            setTotalEquity(equityRes.data);

            // 시스템 로그 페칭 및 병합
            const logsRes = await axios.get('http://localhost:8001/api/strategy/logs');
            setStrategyLogs(prev => mergeLogs(prev, logsRes.data));
        } catch (e) {
            console.error("Failed to fetch strategy pool", e);
        }
    };

    const mergeLogs = (localLogs, serverLogs) => {
        const map = new Map();
        localLogs.forEach(l => map.set(l.id, l));
        serverLogs.forEach(l => map.set(l.id, l));
        return Array.from(map.values()).sort((a, b) => b.id - a.id).slice(0, 50);
    };

    const addToPool = async (coin, recommendation) => {
        try {
            const side = recommendation.includes('HL숏') ? 'sell' : 'buy';
            const res = await axios.post(`http://localhost:8001/api/strategy/add?coin=${coin}&side=${side}&recommendation=${encodeURIComponent(recommendation)}`);
            if (res.data.status === 'success') {
                addLog('Strategy', `${coin} 전략이 풀에 추가되었습니다.`, 'success');
                fetchStrategyPool();
            } else {
                addLog('Strategy', res.data.message, 'error');
            }
        } catch (e) {
            addLog('Strategy', '풀 추가 실패', 'error');
        }
    };

    const toggleStrategy = async (coin, action) => {
        try {
            const res = await axios.post(`http://localhost:8001/api/strategy/toggle?coin=${coin}&action=${action}`);
            if (res.data.status === 'success') {
                addLog('Strategy', res.data.message, 'success');
                fetchStrategyPool();
            } else {
                addLog('Strategy', res.data.message, 'error');
            }
        } catch (e) {
            addLog('Strategy', '상태 변경 실패', 'error');
        }
    };

    const removeStrategy = async (coin) => {
        try {
            const res = await axios.post(`http://localhost:8001/api/strategy/remove?coin=${coin}`);
            if (res.data.status === 'success') {
                addLog('Strategy', `${coin} 삭제 완료`, 'success');
                fetchStrategyPool();
            } else {
                addLog('Strategy', res.data.message, 'error');
            }
        } catch (e) {
            addLog('Strategy', '삭제 실패', 'error');
        }
    };

    const updateStrategyConfig = async (coin, config) => {
        try {
            await axios.post(`http://localhost:8001/api/strategy/update-config?coin=${coin}`, config);
            addLog('Strategy', `${coin} 설정 업데이트 완료`, 'success');
            setEditingCoin(null);
            fetchStrategyPool();
        } catch (e) {
            addLog('Strategy', '설정 업데이트 실패', 'error');
        }
    };

    useEffect(() => {
        fetchData();
        fetchStrategyPool();

        // 데이터 및 풀 갱신 인터벌 통합 관리
        const timer = setInterval(() => {
            fetchData();
            fetchStrategyPool();
        }, 10000);

        return () => clearInterval(timer);
    }, [limit, minLiquidity]); // 설정 변경 시 재설정

    const fetchData = async () => {
        try {
            setLoading(true);
            const response = await axios.get(`http://localhost:8001/api/funding-data`, {
                params: { limit, min_liquidity: minLiquidity }
            });
            setData(response.data);
            setLastUpdated(new Date().toLocaleTimeString());
            setError(null);
        } catch (err) {
            setError('서버 연결 실패. 백엔드가 실행 중인지 확인하세요.');
        } finally {
            setLoading(false);
        }
    };

    // Sync API config to backend on load or when changed
    useEffect(() => {
        const syncConfig = async () => {
            try {
                await axios.post('http://localhost:8001/api/config', apiConfig);
            } catch (e) {
                console.error("Config sync failed", e);
            }
        };
        syncConfig();
        localStorage.setItem('hunter_api_config', JSON.stringify(apiConfig));
    }, [apiConfig]);

    useEffect(() => {
        localStorage.setItem('hunter_limit', limit);
        localStorage.setItem('hunter_min_liq', minLiquidity);
        localStorage.setItem('hunter_hide_neg', hideNegative);
    }, [limit, minLiquidity, hideNegative]);


    const handleSort = (key) => {
        if (sortKey === key) {
            setSortOrder(sortOrder === 'desc' ? 'asc' : 'desc');
        } else {
            setSortKey(key);
            setSortOrder('desc');
        }
    };

    const saveApiConfig = async () => {
        try {
            await axios.post('http://localhost:8001/api/config', apiConfig);
            localStorage.setItem('hunter_api_config', JSON.stringify(apiConfig));
            addLog('System', 'API 설정이 저장되었습니다.', 'success');
            setShowSettings(false);
        } catch (err) {
            addLog('System', '설정 저장 실패', 'error');
        }
    };

    const testConnection = async (exchange) => {
        try {
            setIsTesting(true);
            setConnStatus(prev => ({ ...prev, [exchange]: 'loading' }));
            addLog(exchange, '연결 테스트 시작...', 'info');

            const res = await axios.get(`http://localhost:8001/api/test-connection?exchange=${exchange}`);

            addLog(exchange, res.data.message, res.data.status);
            setConnStatus(prev => ({ ...prev, [exchange]: res.data.status === 'success' ? 'success' : 'error' }));
        } catch (err) {
            addLog(exchange, '연결 시도 중 에러 발생', 'error');
            setConnStatus(prev => ({ ...prev, [exchange]: 'error' }));
        } finally {
            setIsTesting(false);
        }
    };

    const testTinyOrder = async (exchange, side) => {
        try {
            setIsTesting(true);
            const sideKr = side === 'buy' ? '매수' : '매도';
            addLog(exchange, `${testCoin} $90 ${sideKr} 테스트 실행 중...`, 'info');
            const res = await axios.post(`http://localhost:8001/api/test-order?exchange=${exchange}&side=${side}&coin=${testCoin}`);
            addLog(exchange, res.data.message, res.data.status);
        } catch (err) {
            addLog(exchange, '주문 테스트 중 에러 발생', 'error');
        } finally {
            setIsTesting(false);
        }
    };

    const closeAllPositions = async (exchange) => {
        if (!window.confirm(`${exchange.toUpperCase()}의 모든 포지션을 청산하시겠습니까?`)) return;
        try {
            setIsTesting(true);
            addLog(exchange, '전체 청산 시도 중...', 'info');
            const res = await axios.post(`http://localhost:8001/api/close-all?exchange=${exchange}`);
            addLog(exchange, res.data.message, res.data.status);
        } catch (err) {
            addLog(exchange, '전체 청산 중 에러 발생', 'error');
        } finally {
            setIsTesting(false);
        }
    };

    const manualLogSave = async () => {
        try {
            const res = await axios.post('http://localhost:8001/api/test-log-save');
            if (res.data.status === 'success') {
                addLog('System', 'Log save triggered manually: Check logs/YYYY-MM-DD.txt', 'success');
            } else {
                addLog('System', `Manual log save failed: ${res.data.message}`, 'error');
            }
        } catch (error) {
            addLog('System', `Manual log save error: ${error.message}`, 'error');
        }
    };

    const addLog = (tag, msg, type = 'info') => {
        const newLog = {
            id: Date.now(),
            time: new Date().toLocaleTimeString(),
            tag,
            msg,
            type
        };
        setStrategyLogs(prev => [newLog, ...prev].slice(0, 50));
    };

    const sortedData = [...data]
        .filter(item => {
            if (!hideNegative) return true;
            return (item.gap_8h_apy === undefined || item.gap_8h_apy >= 0) &&
                (item.gap_1d_apy === undefined || item.gap_1d_apy >= 0) &&
                (item.gap_7d_apy === undefined || item.gap_7d_apy >= 0);
        })
        .sort((a, b) => {
            const aVal = a[sortKey] || 0;
            const bVal = b[sortKey] || 0;
            return sortOrder === 'desc' ? bVal - aVal : aVal - bVal;
        });

    const formatPercent = (val) => (val !== undefined ? val.toFixed(1) + '%' : '--%');
    const formatRaw = (val) => (val !== undefined ? (val * 100).toFixed(4) + '%' : '--%');
    const formatUSD = (val) => val > 1000000 ? '$' + (val / 1000000).toFixed(1) + 'M' : '$' + val.toLocaleString();

    const GapCell = ({ raw, apy, size = "md" }) => (
        <div className="flex flex-col">
            <span className={`${size === "lg" ? "text-2xl" : "text-lg"} font-black ${apy < 0 ? 'text-rose-400' : 'text-blue-400'} tracking-tighter`}>
                {formatRaw(raw)}
            </span>
            <span className={`text-[10px] font-bold ${apy < 0 ? 'text-rose-400/90' : 'text-slate-500'} uppercase tracking-widest`}>
                NET APY: {formatPercent(apy)}
            </span>
        </div>
    );

    return (
        <div className="min-h-screen bg-[#0a0f1e] text-slate-100 font-sans selection:bg-indigo-500/30">
            {/* Settings Modal */}
            {showSettings && (
                <div className="fixed inset-0 z-50 flex items-center justify-center p-6 backdrop-blur-md bg-black/40 animate-in fade-in duration-300">
                    <div className="bg-[#161d31] w-full max-w-2xl rounded-[3rem] border border-white/10 shadow-[0_0_100px_rgba(0,0,0,0.8)] overflow-hidden">
                        <div className="p-8 border-b border-white/5 flex justify-between items-center">
                            <h2 className="text-2xl font-black italic flex items-center gap-3">
                                <Settings className="text-indigo-400" /> EXCHANGE SETTINGS
                            </h2>
                            <button onClick={() => setShowSettings(false)} className="p-2 hover:bg-white/5 rounded-xl transition-all">
                                <XCircle className="text-slate-500" />
                            </button>
                        </div>

                        <div className="p-8 grid grid-cols-1 md:grid-cols-2 gap-8">
                            {/* Binance Config */}
                            <div className="space-y-4">
                                <h3 className="text-xs font-black text-indigo-400 uppercase tracking-widest flex items-center gap-2">
                                    <div className="w-1.5 h-1.5 bg-indigo-500 rounded-full"></div> BINANCE FUTURES
                                </h3>
                                <input
                                    placeholder="API Key"
                                    value={apiConfig.binance_key}
                                    onChange={e => setApiConfig({ ...apiConfig, binance_key: e.target.value })}
                                    className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-sm focus:border-indigo-500 outline-none transition-all"
                                />
                                <input
                                    type="password"
                                    placeholder="Secret Key"
                                    value={apiConfig.binance_secret}
                                    onChange={e => setApiConfig({ ...apiConfig, binance_secret: e.target.value })}
                                    className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-sm focus:border-indigo-500 outline-none transition-all"
                                />
                                <button
                                    onClick={() => testConnection('binance')}
                                    disabled={isTesting}
                                    className="w-full py-3 bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 border border-indigo-500/20 rounded-2xl text-xs font-black transition-all"
                                >
                                    TEST CONNECTION
                                </button>
                            </div>

                            {/* Hyperliquid Config */}
                            <div className="space-y-4">
                                <h3 className="text-xs font-black text-emerald-400 uppercase tracking-widest flex items-center gap-2">
                                    <div className="w-1.5 h-1.5 bg-emerald-500 rounded-full"></div> HYPERLIQUID
                                </h3>
                                <input
                                    placeholder="Account Address (0x...)"
                                    value={apiConfig.hl_address}
                                    onChange={e => setApiConfig({ ...apiConfig, hl_address: e.target.value })}
                                    className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-sm focus:border-emerald-500 outline-none transition-all"
                                />
                                <div className="text-[9px] text-slate-500 px-2 font-bold uppercase tracking-tighter">↑ Balance tracking address</div>

                                <input
                                    placeholder="API Agent Wallet (0x...)"
                                    value={apiConfig.hl_wallet_address}
                                    onChange={e => setApiConfig({ ...apiConfig, hl_wallet_address: e.target.value })}
                                    className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-sm focus:border-emerald-500 outline-none transition-all"
                                />
                                <div className="text-[9px] text-indigo-400/70 px-2 font-bold uppercase tracking-tighter">↑ Trading agent address</div>

                                <input
                                    type="password"
                                    placeholder="Private Key (Secret)"
                                    value={apiConfig.hl_private_key}
                                    onChange={e => setApiConfig({ ...apiConfig, hl_private_key: e.target.value })}
                                    className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-sm focus:border-emerald-500 outline-none transition-all"
                                />
                                <button
                                    onClick={() => testConnection('hl')}
                                    disabled={isTesting}
                                    className="w-full py-3 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/20 rounded-2xl text-xs font-black transition-all"
                                >
                                    TEST CONNECTION
                                </button>
                            </div>
                        </div>

                        <div className="p-8 bg-black/20 flex gap-4">
                            <button
                                onClick={saveApiConfig}
                                className="flex-1 py-4 bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 rounded-2xl font-black text-sm transition-all shadow-xl active:scale-95"
                            >
                                SAVE CONFIGURATION
                            </button>
                        </div>
                    </div>
                </div>
            )}

            <div className="p-6 lg:p-12">
                {/* Header Section */}
                <div className="flex flex-col xl:flex-row justify-between items-start xl:items-end mb-12 gap-8">
                    <div>
                        <div className="flex items-center gap-3 mb-4">
                            <div className="w-2.5 h-2.5 bg-emerald-400 rounded-full animate-ping pointer-events-none"></div>
                            <span className="text-[10px] font-black text-emerald-400 tracking-[0.4em] uppercase opacity-90">SYSTEM OPERATIONAL</span>
                        </div>
                        <h1 className="text-7xl font-black tracking-tighter bg-gradient-to-br from-white via-blue-100 to-indigo-300 bg-clip-text text-transparent italic leading-[0.9]">
                            HYPERLIQUID<br />HUNTER
                        </h1>
                        <div className="text-slate-500 mt-6 flex flex-wrap items-center gap-4 font-bold text-lg">
                            <div className="flex items-center gap-2">
                                <Activity size={20} className="text-indigo-500" />
                                Arbitrage Intelligence
                            </div>
                            <div className="flex items-center gap-2 px-3 py-1 bg-white/5 rounded-full text-[10px] text-slate-400 border border-white/5 uppercase tracking-tighter">
                                <ShieldCheck size={14} className="text-emerald-500" />
                                Net APY includes 0.17% roundtrip fees
                            </div>
                        </div>
                    </div>

                    <div className="flex flex-col gap-6 w-full xl:w-auto">
                        {/* Top Toolbar */}
                        <div className="bg-white/[0.03] backdrop-blur-3xl rounded-[2.5rem] p-3 pl-8 flex flex-wrap items-center gap-8 border border-white/10 shadow-2xl">
                            <button
                                onClick={() => setHideNegative(!hideNegative)}
                                className={`flex items-center gap-4 px-6 py-4 rounded-[1.5rem] border transition-all duration-500 ${hideNegative
                                    ? "bg-rose-500/20 border-rose-500/40 text-rose-400 shadow-[0_0_20px_rgba(244,63,94,0.3)]"
                                    : "bg-white/5 border-white/5 text-slate-400 hover:bg-white/10"
                                    }`}
                            >
                                {hideNegative ? <Clock size={18} /> : <ShieldCheck size={18} className="text-emerald-500" />}
                                <div className="flex flex-col items-start leading-none">
                                    <span className="text-[10px] font-black uppercase tracking-widest opacity-60">Visibility</span>
                                    <span className="text-sm font-black mt-1">{hideNegative ? '마이너스 숨김' : '모두 표시'}</span>
                                </div>
                            </button>

                            <div className="flex items-center gap-4 pl-6 border-l border-white/10">
                                <Database size={18} className="text-blue-400" />
                                <div className="flex flex-col">
                                    <span className="text-[10px] font-black uppercase tracking-widest text-slate-500">Analysis Limit</span>
                                    <input
                                        type="number"
                                        value={limit}
                                        onChange={e => setLimit(Number(e.target.value))}
                                        className="bg-transparent border-none p-0 focus:ring-0 text-lg font-black w-14 text-blue-100"
                                    />
                                </div>
                            </div>

                            <div className="flex items-center gap-4 pl-6 border-l border-white/10">
                                <Settings size={18} className="text-indigo-400" />
                                <div className="flex flex-col">
                                    <span className="text-[10px] font-black uppercase tracking-widest text-slate-500">Min OI ($)</span>
                                    <input
                                        type="number"
                                        value={minLiquidity}
                                        onChange={e => setMinLiquidity(Number(e.target.value))}
                                        className="bg-transparent border-none p-0 focus:ring-0 text-lg font-black w-28 text-indigo-100"
                                    />
                                </div>
                            </div>

                            <div className="flex gap-2 ml-4">
                                <button onClick={() => setShowSettings(true)} className="p-5 bg-white/5 hover:bg-white/10 text-white rounded-[1.5rem] border border-white/10 transition-all hover:scale-105 active:scale-95 shadow-lg">
                                    <Key size={20} />
                                </button>
                                <button onClick={fetchData} className="p-5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-[1.5rem] shadow-[0_10px_30px_rgba(79,70,229,0.4)] transition-all hover:scale-105 active:scale-95">
                                    <RefreshCw size={20} className={loading ? "animate-spin" : ""} />
                                </button>
                            </div>
                        </div>
                    </div>
                </div>

                {/* Strategy Pool & Integrated Console (Real Trading) */}
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 mb-12 items-stretch">
                    {/* Left: Strategy Pool */}
                    <div className="lg:col-span-2 glass rounded-[3.5rem] p-10 border border-white/5 shadow-2xl flex flex-col">
                        <div className="flex justify-between items-center mb-10">
                            <div>
                                <h2 className="text-3xl font-black italic flex items-center gap-3">
                                    <Zap className="text-amber-400" /> STRATEGY POOL
                                </h2>
                                <p className="text-slate-500 font-bold mt-2 text-xs">
                                    Total Equity: <span className="text-indigo-400 font-black">${totalEquity.total.toLocaleString()}</span> (BN: ${totalEquity.details.binance.toLocaleString()} / HL: ${totalEquity.details.hl.toLocaleString()})
                                </p>
                            </div>
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 overflow-y-auto pr-2 custom-scrollbar flex-1" style={{ maxHeight: '500px' }}>
                            {Object.entries(strategyPool).map(([coin, strategy]) => (
                                <div key={coin} className={`relative overflow-hidden group transition-all duration-500 rounded-[2.5rem] border-2 p-6 ${strategy.is_running ? 'bg-indigo-500/10 border-indigo-500/30' : 'bg-black/20 border-white/5'}`}>
                                    <div className="flex justify-between items-start mb-4">
                                        <div className="flex items-center gap-4">
                                            <div className="w-10 h-10 rounded-xl bg-white/5 flex items-center justify-center font-black text-xs text-slate-400">
                                                {coin.substring(0, 2)}
                                            </div>
                                            <div>
                                                <h4 className="text-lg font-black text-white">{coin}</h4>
                                                <span className={`text-[9px] font-black uppercase tracking-widest ${strategy.side === 'buy' ? 'text-blue-400' : 'text-rose-400'}`}>
                                                    {strategy.recommendation}
                                                </span>
                                            </div>
                                        </div>
                                        <div className="text-right">
                                            {(() => {
                                                const currentItem = data.find(d => d.token === coin);
                                                return currentItem ? (
                                                    <div className="flex flex-col items-end">
                                                        <span className={`text-lg font-black tracking-tighter ${currentItem.gap_now < 0 ? 'text-rose-400' : 'text-blue-400'}`}>
                                                            {formatRaw(currentItem.gap_now_raw)}
                                                        </span>
                                                        <span className="text-[8px] font-black text-slate-500 uppercase tracking-tighter">
                                                            NOW APY: {formatPercent(currentItem.gap_now)}
                                                        </span>
                                                    </div>
                                                ) : (
                                                    <span className="text-[8px] font-black text-slate-700 uppercase">OFFLINE</span>
                                                );
                                            })()}
                                        </div>
                                    </div>

                                    <div className="grid grid-cols-2 gap-3 mb-6">
                                        <div className="bg-black/20 rounded-xl p-3">
                                            <div className="text-[8px] font-black text-slate-500 uppercase tracking-widest mb-1">Weight</div>
                                            <div className="text-sm font-black text-white">{strategy.config.position_weight_pct}%</div>
                                        </div>
                                        <div className="bg-black/20 rounded-xl p-3">
                                            <div className="text-[8px] font-black text-slate-500 uppercase tracking-widest mb-1">Lev</div>
                                            <div className="text-sm font-black text-white">{strategy.config.leverage}x</div>
                                        </div>
                                        <div className={`col-span-2 rounded-xl p-2 border flex justify-between items-center ${strategy.config.auto_restart ? 'bg-indigo-500/10 border-indigo-500/30' : 'bg-black/10 border-white/5 opacity-50'}`}>
                                            <span className="text-[8px] font-black uppercase tracking-wider px-2">Auto Restart</span>
                                            <span className={`text-[9px] font-black px-3 py-1 rounded-lg ${strategy.config.auto_restart ? 'bg-indigo-500 text-white' : 'bg-slate-800 text-slate-500'}`}>
                                                {strategy.config.auto_restart ? `ACTIVE (>= ${strategy.config.restart_min_gap}%)` : 'OFF'}
                                            </span>
                                        </div>
                                    </div>

                                    <div className="flex gap-2">
                                        <button
                                            onClick={() => strategy.is_running ? toggleStrategy(coin, 'stop') : toggleStrategy(coin, 'start')}
                                            className={`flex-1 py-3 rounded-xl text-[10px] font-black transition-all active:scale-95 ${strategy.is_running ? 'bg-rose-500/20 text-rose-400 border border-rose-500/20 hover:bg-rose-500/30' : 'bg-emerald-500 text-white shadow-lg shadow-emerald-900/40 hover:bg-emerald-400'}`}
                                        >
                                            {strategy.is_running ? 'STOP' : 'START'}
                                        </button>
                                        <button
                                            onClick={() => setEditingCoin(coin)}
                                            className="px-4 py-3 bg-white/5 hover:bg-white/10 text-white border border-white/5 rounded-xl text-xs font-black transition-all"
                                        >
                                            <Settings size={14} />
                                        </button>
                                        <button
                                            onClick={() => removeStrategy(coin)}
                                            className="px-4 py-3 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/20 rounded-xl text-xs font-black transition-all"
                                        >
                                            <XCircle size={14} />
                                        </button>
                                    </div>
                                </div>
                            ))}
                            {Object.keys(strategyPool).length === 0 && (
                                <div className="col-span-full border-2 border-dashed border-white/5 rounded-[2.5rem] py-20 text-center flex flex-col items-center gap-4 text-slate-600">
                                    <Activity size={30} className="opacity-20" />
                                    <span className="font-bold text-[10px] tracking-widest uppercase">No strategies added to pool</span>
                                </div>
                            )}
                        </div>
                    </div>

                    {/* Right: Integrated Control Panel */}
                    <div className="lg:col-span-1 flex flex-col gap-8 h-full">
                        {/* Compact Execution Test Station */}
                        <div className="glass rounded-[3rem] p-8 border border-white/5 shadow-2xl overflow-hidden shrink-0">
                            <div className="flex justify-between items-center mb-6">
                                <h3 className="text-[10px] font-black text-slate-500 tracking-[0.2em] uppercase">Test Station</h3>
                                <select
                                    value={testCoin}
                                    onChange={(e) => setTestCoin(e.target.value)}
                                    className="bg-black/40 border border-white/10 rounded-xl px-4 py-2 text-[10px] font-black text-indigo-400 outline-none focus:border-indigo-500 transition-all cursor-pointer"
                                >
                                    {majorCoins.map(coin => (
                                        <option key={coin} value={coin}>{coin}</option>
                                    ))}
                                </select>
                            </div>

                            <div className="grid grid-cols-2 gap-4 mb-6">
                                <div className="space-y-3">
                                    <div className="text-[9px] font-black text-slate-600 uppercase tracking-widest px-1 flex justify-between">
                                        Binance
                                        <div className={`w-1.5 h-1.5 rounded-full ${connStatus.binance === 'success' ? 'bg-emerald-500 shadow-[0_0_5px_rgba(16,185,129,0.5)]' : 'bg-slate-700'}`}></div>
                                    </div>
                                    <div className="flex gap-1.5">
                                        <button onClick={() => testTinyOrder('binance', 'buy')} disabled={isTesting} className="flex-1 py-3 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/20 rounded-xl text-[9px] font-black text-emerald-400 transition-all active:scale-95">BUY</button>
                                        <button onClick={() => testTinyOrder('binance', 'sell')} disabled={isTesting} className="flex-1 py-3 bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/20 rounded-xl text-[9px] font-black text-rose-400 transition-all active:scale-95">SELL</button>
                                    </div>
                                    <button onClick={() => closeAllPositions('binance')} disabled={isTesting} className="w-full py-2 bg-rose-600/20 hover:bg-rose-600/40 border border-rose-600/30 rounded-xl text-[9px] font-black text-rose-500 transition-all mt-1">CLOSE ALL</button>
                                </div>
                                <div className="space-y-3">
                                    <div className="text-[9px] font-black text-slate-600 uppercase tracking-widest px-1 flex justify-between">
                                        Hyperliquid
                                        <div className={`w-1.5 h-1.5 rounded-full ${connStatus.hl === 'success' ? 'bg-emerald-500 shadow-[0_0_5px_rgba(16,185,129,0.5)]' : 'bg-slate-700'}`}></div>
                                    </div>
                                    <div className="flex gap-1.5">
                                        <button onClick={() => testTinyOrder('hl', 'buy')} disabled={isTesting} className="flex-1 py-3 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/20 rounded-xl text-[9px] font-black text-emerald-400 transition-all active:scale-95">BUY</button>
                                        <button onClick={() => testTinyOrder('hl', 'sell')} disabled={isTesting} className="flex-1 py-3 bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/20 rounded-xl text-[9px] font-black text-rose-400 transition-all active:scale-95">SELL</button>
                                    </div>
                                    <button onClick={() => closeAllPositions('hl')} disabled={isTesting} className="w-full py-2 bg-rose-600/20 hover:bg-rose-600/40 border border-rose-600/30 rounded-xl text-[9px] font-black text-rose-500 transition-all mt-1">CLOSE ALL</button>
                                </div>
                            </div>
                        </div>

                        {/* Integrated System Logs */}
                        <div className="bg-black/40 rounded-[3rem] border border-white/5 p-8 font-mono flex flex-col h-[350px]">
                            <div className="flex items-center justify-between mb-6 pb-6 border-b border-white/5 shrink-0">
                                <div className="flex items-center gap-2">
                                    <Terminal size={14} className="text-indigo-400" />
                                    <span className="text-[11px] font-black uppercase tracking-widest text-indigo-300">System Logs</span>
                                </div>
                                <button
                                    onClick={manualLogSave}
                                    className="px-3 py-1.5 bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 border border-indigo-500/20 rounded-lg text-[9px] font-black transition-all active:scale-95"
                                >
                                    SAVE LOGS
                                </button>
                            </div>
                            <div className="space-y-4 overflow-y-auto flex-1 text-[10px] pr-2 custom-scrollbar">
                                {strategyLogs.map(log => (
                                    <div key={log.id} className="animate-in slide-in-from-left-2 duration-300 leading-relaxed border-l-2 border-white/5 pl-4 ml-1">
                                        <span className="text-slate-600 block text-[8px] mb-1">[{log.time}]</span>
                                        <div className="flex items-start gap-2">
                                            <span className={`font-black shrink-0 ${log.type === 'success' ? 'text-emerald-400' : log.type === 'error' ? 'text-rose-400' : 'text-indigo-400'}`}>
                                                {log.tag}
                                            </span>
                                            <span className="text-slate-300 overflow-wrap-anywhere">{log.msg}</span>
                                        </div>
                                    </div>
                                ))}
                                {strategyLogs.length === 0 && <div className="text-slate-700 italic text-center py-20 flex flex-col items-center gap-2">
                                    <div className="w-1 h-1 bg-slate-800 rounded-full animate-bounce"></div>
                                    Listening for system events...
                                </div>}
                            </div>
                        </div>
                    </div>
                </div>

                {/* Intelligence Assets Table */}
                <div className="mb-12 glass rounded-[3.5rem] overflow-hidden shadow-2xl border border-white/5">
                    <table className="w-full text-left border-collapse min-w-[1200px]">
                        <thead>
                            <tr className="bg-white/[0.02] text-slate-500 text-[10px] uppercase font-black tracking-[0.2em] border-b border-white/5">
                                <th className="px-10 py-10">Asset</th>
                                <th className="px-10 py-10 cursor-pointer hover:text-indigo-400 transition-all" onClick={() => handleSort('gap_now')}>
                                    Now {sortKey === 'gap_now' && (sortOrder === 'desc' ? ' ↓' : ' ↑')}
                                </th>
                                <th className="px-10 py-10 cursor-pointer hover:text-indigo-400 transition-all bg-white/[0.01]" onClick={() => handleSort('gap_8h_apy')}>
                                    8H TOTAL {sortKey === 'gap_8h_apy' && (sortOrder === 'desc' ? ' ↓' : ' ↑')}
                                </th>
                                <th className="px-10 py-10 cursor-pointer hover:text-indigo-400 transition-all bg-white/[0.01]" onClick={() => handleSort('gap_1d_apy')}>
                                    1D TOTAL {sortKey === 'gap_1d_apy' && (sortOrder === 'desc' ? ' ↓' : ' ↑')}
                                </th>
                                <th className="px-10 py-10 cursor-pointer hover:text-indigo-400 transition-all bg-white/[0.01]" onClick={() => handleSort('gap_7d_apy')}>
                                    7D TOTAL {sortKey === 'gap_7d_apy' && (sortOrder === 'desc' ? ' ↓' : ' ↑')}
                                </th>
                                <th className="px-10 py-10 cursor-pointer hover:text-indigo-400 transition-all" onClick={() => handleSort('entry_capacity')}>
                                    Entry Cap {sortKey === 'entry_capacity' && (sortOrder === 'desc' ? ' ↓' : ' ↑')}
                                </th>
                                <th className="px-10 py-10 text-center">Execution</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-white/5">
                            {sortedData.map(item => (
                                <tr key={item.token} className="hover:bg-indigo-500/[0.03] transition-all duration-300 group">
                                    <td className="px-10 py-8">
                                        <div className="flex items-center gap-6">
                                            <div className="w-14 h-14 rounded-3xl bg-slate-800 flex items-center justify-center font-black text-sm text-slate-500 group-hover:bg-indigo-600 transition-all group-hover:text-white shadow-xl">
                                                {item.token.substring(0, 2)}
                                            </div>
                                            <span className="font-black text-3xl tracking-tighter group-hover:text-white transition-colors uppercase">{item.token}</span>
                                        </div>
                                    </td>
                                    <td className="px-10 py-8"><GapCell raw={item.gap_now_raw} apy={item.gap_now} size="lg" /></td>
                                    <td className="px-10 py-8 bg-white/[0.005]"><GapCell raw={item.gap_8h_raw} apy={item.gap_8h_apy} /></td>
                                    <td className="px-10 py-8 bg-white/[0.005]"><GapCell raw={item.gap_1d_raw} apy={item.gap_1d_apy} /></td>
                                    <td className="px-10 py-8 bg-white/[0.005]"><GapCell raw={item.gap_7d_raw} apy={item.gap_7d_apy} /></td>
                                    <td className="px-10 py-8">
                                        <span className="text-xl font-black text-slate-200 tracking-tighter">{formatUSD(item.entry_capacity)}</span>
                                    </td>
                                    <td className="px-10 py-8">
                                        <div className={`px-6 py-4 rounded-[1.5rem] border-2 text-xs font-black flex items-center justify-center gap-3 transition-all group-hover:scale-105 active:scale-95 ${item.recommendation.includes('HL숏')
                                            ? "bg-rose-500/10 border-rose-500/20 text-rose-400 shadow-xl shadow-rose-900/10"
                                            : "bg-emerald-500/10 border-emerald-500/20 text-emerald-400 shadow-xl shadow-emerald-900/10"
                                            }`}>
                                            {item.recommendation.includes('HL숏') ? <TrendingDown size={16} /> : <TrendingUp size={16} />}
                                            {item.recommendation}
                                        </div>
                                        <button
                                            onClick={() => addToPool(item.token, item.recommendation)}
                                            className="mt-2 w-full py-2 bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 text-[10px] font-black rounded-xl border border-indigo-500/20 transition-all"
                                        >
                                            + ADD TO STRATEGY POOL
                                        </button>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>


                {/* Individual Strategy Config Modal */}
                {editingCoin && (
                    <div className="fixed inset-0 z-[60] flex items-center justify-center p-6 backdrop-blur-xl bg-black/60 animate-in fade-in zoom-in-95 duration-200">
                        <div className="bg-[#161d31] w-full max-w-lg rounded-[3.5rem] border border-white/10 shadow-[0_0_100px_rgba(0,0,0,0.5)] p-10">
                            <h3 className="text-2xl font-black italic mb-8 flex items-center gap-3 text-white">
                                <Settings className="text-indigo-400" /> {editingCoin} SETTINGS
                            </h3>
                            <div className="space-y-6">
                                <div className="grid grid-cols-2 gap-6">
                                    <div className="space-y-2">
                                        <label className="text-[10px] font-black text-slate-500 uppercase tracking-widest px-2">Weight (%)</label>
                                        <input
                                            type="number"
                                            value={strategyPool[editingCoin].config.position_weight_pct}
                                            onChange={e => {
                                                const newP = { ...strategyPool };
                                                newP[editingCoin].config.position_weight_pct = Number(e.target.value);
                                                setStrategyPool(newP);
                                            }}
                                            className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-white outline-none focus:border-indigo-500 transition-all font-black"
                                        />
                                    </div>
                                    <div className="space-y-2">
                                        <label className="text-[10px] font-black text-slate-500 uppercase tracking-widest px-2">Leverage</label>
                                        <input
                                            type="number"
                                            value={strategyPool[editingCoin].config.leverage}
                                            onChange={e => {
                                                const newP = { ...strategyPool };
                                                newP[editingCoin].config.leverage = Number(e.target.value);
                                                setStrategyPool(newP);
                                            }}
                                            className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-white outline-none focus:border-indigo-500 transition-all font-black"
                                        />
                                    </div>
                                </div>
                                <div className="grid grid-cols-2 gap-6">
                                    <div className="space-y-2">
                                        <label className="text-[10px] font-black text-slate-500 uppercase tracking-widest px-2">Take Profit (%)</label>
                                        <input
                                            type="number"
                                            value={strategyPool[editingCoin].config.take_profit_pct}
                                            onChange={e => {
                                                const newP = { ...strategyPool };
                                                newP[editingCoin].config.take_profit_pct = Number(e.target.value);
                                                setStrategyPool(newP);
                                            }}
                                            className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-white outline-none focus:border-indigo-500 transition-all font-black"
                                        />
                                    </div>
                                    <div className="space-y-2">
                                        <label className="text-[10px] font-black text-slate-500 uppercase tracking-widest px-2">Min Funding Diff</label>
                                        <input
                                            type="number"
                                            step="0.0001"
                                            value={strategyPool[editingCoin].config.min_funding_diff}
                                            onChange={e => {
                                                const newP = { ...strategyPool };
                                                newP[editingCoin].config.min_funding_diff = Number(e.target.value);
                                                setStrategyPool(newP);
                                            }}
                                            className="w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-white outline-none focus:border-indigo-500 transition-all font-black"
                                        />
                                    </div>
                                </div>
                                <div className="grid grid-cols-2 gap-6 bg-indigo-500/5 p-6 rounded-[2.5rem] border border-indigo-500/10">
                                    <div className="space-y-4">
                                        <label className="text-[10px] font-black text-indigo-400 uppercase tracking-widest px-2 flex items-center gap-2">
                                            <RefreshCw size={12} /> Auto Restart
                                        </label>
                                        <button
                                            onClick={() => {
                                                const newP = { ...strategyPool };
                                                newP[editingCoin].config.auto_restart = !newP[editingCoin].config.auto_restart;
                                                setStrategyPool(newP);
                                            }}
                                            className={`w-full py-3 rounded-2xl text-[10px] font-black transition-all ${strategyPool[editingCoin].config.auto_restart ? 'bg-indigo-500 text-white shadow-lg' : 'bg-slate-800 text-slate-500'}`}
                                        >
                                            {strategyPool[editingCoin].config.auto_restart ? 'ENABLED' : 'DISABLED'}
                                        </button>
                                    </div>
                                    <div className="space-y-2">
                                        <label className="text-[10px] font-black text-indigo-400 uppercase tracking-widest px-2">Restart Target Gap (%)</label>
                                        <input
                                            type="number"
                                            step="0.001"
                                            disabled={!strategyPool[editingCoin].config.auto_restart}
                                            value={strategyPool[editingCoin].config.restart_min_gap}
                                            onChange={e => {
                                                const newP = { ...strategyPool };
                                                newP[editingCoin].config.restart_min_gap = Number(e.target.value);
                                                setStrategyPool(newP);
                                            }}
                                            className={`w-full bg-black/40 border border-white/5 rounded-2xl px-5 py-3 text-white outline-none focus:border-indigo-500 transition-all font-black ${!strategyPool[editingCoin].config.auto_restart && 'opacity-30'}`}
                                        />
                                    </div>
                                </div>
                            </div>
                            <div className="flex gap-4 mt-10">
                                <button onClick={() => setEditingCoin(null)} className="flex-1 py-4 bg-white/5 hover:bg-white/10 rounded-2xl font-black text-xs text-slate-300 transition-all active:scale-95">CANCEL</button>
                                <button onClick={() => updateStrategyConfig(editingCoin, strategyPool[editingCoin].config)} className="flex-1 py-4 bg-indigo-600 hover:bg-indigo-500 rounded-2xl font-black text-xs text-white shadow-xl active:scale-95 shadow-indigo-900/40">APPLY SETTINGS</button>
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </div >
    );
};

export default Dashboard;
