import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).parent

SYMBOLS = [s.strip().upper() for s in os.getenv(
    "SYMBOLS",
    "BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT,XRPUSDT,DOGEUSDT,ADAUSDT,AVAXUSDT,LINKUSDT,TRXUSDT",
).split(",") if s.strip()]
TIMEFRAMES = ["15m", "1h", "4h", "1d"]
REFRESH = int(os.getenv("REFRESH_SECONDS", "60"))
ATR_MULT = float(os.getenv("ATR_SL_MULT", "1.5"))   # SL distance = ATR * this
MIN_SCORE = int(os.getenv("MIN_SCORE", "3"))        # signal threshold

BYBIT_TF = {"15m": "15", "1h": "60", "4h": "240", "1d": "D"}
BINANCE_HOSTS = ["https://data-api.binance.vision", "https://api.binance.com"]

RESULTS: dict = {}
STATE = {"updated": None, "source": None, "errors": 0}


# ---------------- Data ----------------
async def fetch_klines(client: httpx.AsyncClient, symbol: str, tf: str, limit: int = 300):
    """Returns candles oldest->newest as list of (o,h,l,c,v). Tries Binance, then Bybit."""
    for host in BINANCE_HOSTS:
        try:
            r = await client.get(f"{host}/api/v3/klines",
                                 params={"symbol": symbol, "interval": tf, "limit": limit})
            if r.status_code == 200:
                STATE["source"] = "Binance"
                return [(float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]))
                        for k in r.json()]
        except Exception:
            pass
    try:
        r = await client.get("https://api.bybit.com/v5/market/kline",
                             params={"category": "spot", "symbol": symbol,
                                     "interval": BYBIT_TF[tf], "limit": limit})
        if r.status_code == 200:
            rows = r.json()["result"]["list"][::-1]
            STATE["source"] = "Bybit"
            return [(float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]))
                    for k in rows]
    except Exception:
        pass
    return None


# ---------------- Indicators ----------------
def ema(vals, p):
    k = 2 / (p + 1)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(closes, p=14):
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    ag = sum(gains[:p]) / p
    al = sum(losses[:p]) / p
    for i in range(p, len(gains)):
        ag = (ag * (p - 1) + gains[i]) / p
        al = (al * (p - 1) + losses[i]) / p
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def atr(candles, p=14):
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = candles[i][1], candles[i][2], candles[i - 1][3]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    a = sum(trs[:p]) / p
    for t in trs[p:]:
        a = (a * (p - 1) + t) / p
    return a


def fmt(x):
    if x >= 100:
        return round(x, 2)
    if x >= 1:
        return round(x, 4)
    return round(x, 6)


# ---------------- Strategy ----------------
def analyze(candles):
    candles = candles[:-1]  # last candle abhi band nahi hui, isko ignore karo
    if len(candles) < 210:
        return None
    closes = [c[3] for c in candles]
    price = closes[-1]
    e20, e50, e200 = ema(closes, 20)[-1], ema(closes, 50)[-1], ema(closes, 200)[-1]
    r = rsi(closes)
    a = atr(candles)
    m = [x - y for x, y in zip(ema(closes, 12), ema(closes, 26))]
    sig = ema(m, 9)
    hist = [x - y for x, y in zip(m, sig)]
    h_now, h_prev = hist[-1], hist[-2]
    vol = [c[4] for c in candles]
    vol_ok = vol[-1] > (sum(vol[-21:-1]) / 20)

    score, reasons = 0, []
    if price > e50 > e200:
        score += 2; reasons.append("Price > EMA50 > EMA200 (uptrend)")
    elif price < e50 < e200:
        score -= 2; reasons.append("Price < EMA50 < EMA200 (downtrend)")
    if e20 > e50:
        score += 1; reasons.append("EMA20 EMA50 ke upar")
    elif e20 < e50:
        score -= 1; reasons.append("EMA20 EMA50 ke neeche")
    if 50 < r < 70:
        score += 1; reasons.append(f"RSI {r:.0f} bullish momentum")
    elif 30 < r < 50:
        score -= 1; reasons.append(f"RSI {r:.0f} bearish momentum")
    elif r >= 70:
        score -= 1; reasons.append(f"RSI {r:.0f} overbought (risk)")
    elif r <= 30:
        score += 1; reasons.append(f"RSI {r:.0f} oversold (bounce chance)")
    if h_now > 0 and h_now > h_prev:
        score += 1; reasons.append("MACD bullish aur barh raha")
    elif h_now < 0 and h_now < h_prev:
        score -= 1; reasons.append("MACD bearish aur gir raha")
    if vol_ok and score != 0:
        score += 1 if score > 0 else -1
        reasons.append("Volume average se zyada")

    if score >= MIN_SCORE:
        side = "LONG"
    elif score <= -MIN_SCORE:
        side = "SHORT"
    else:
        side = "WAIT"

    out = {"side": side, "score": score, "strength": min(95, int(abs(score) / 6 * 100)),
           "price": fmt(price), "rsi": round(r, 1), "reasons": reasons}
    if side != "WAIT":
        risk = a * ATR_MULT
        d = 1 if side == "LONG" else -1
        out.update({
            "entry": fmt(price),
            "sl": fmt(price - d * risk),
            "tp1": fmt(price + d * risk * 1.5),
            "tp2": fmt(price + d * risk * 2.5),
            "tp3": fmt(price + d * risk * 4),
            "risk_pct": round(risk / price * 100, 2),
        })
    return out


# ---------------- Background scanner ----------------
async def scan_once(client):
    sem = asyncio.Semaphore(6)

    async def one(sym, tf):
        async with sem:
            c = await fetch_klines(client, sym, tf)
        if not c:
            STATE["errors"] += 1
            return
        res = analyze(c)
        if res:
            res.update({"symbol": sym, "tf": tf, "time": int(time.time())})
            RESULTS[(sym, tf)] = res

    await asyncio.gather(*[one(s, t) for s in SYMBOLS for t in TIMEFRAMES])
    STATE["updated"] = int(time.time())


async def loop():
    async with httpx.AsyncClient(timeout=15) as client:
        while True:
            try:
                await scan_once(client)
            except Exception:
                STATE["errors"] += 1
            await asyncio.sleep(REFRESH)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(loop())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/signals")
def signals(tf: str = "1h"):
    rows = [v for (s, t), v in RESULTS.items() if t == tf]
    rows.sort(key=lambda x: (x["side"] == "WAIT", -abs(x["score"])))
    return {"tf": tf, "updated": STATE["updated"], "source": STATE["source"], "signals": rows}


@app.get("/api/config")
def config():
    return {"symbols": SYMBOLS, "timeframes": TIMEFRAMES, "refresh": REFRESH}


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")
