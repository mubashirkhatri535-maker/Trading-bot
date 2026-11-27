import os
from datetime import datetime, timezone
from flask import Flask, jsonify, render_template, request
import yfinance as yf
import pandas as pd

app = Flask(__name__, template_folder=".")

TIMEFRAMES = {
    "5m": ("5m", "5d"),
    "15m": ("15m", "5d"),
    "1h": ("60m", "1mo"),
    "4h": ("1h", "3mo"),
}


def rsi(series, period=14):
    delta = series.diff()
    gains = delta.clip(lower=0).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    losses = (-delta.clip(upper=0)).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    rs = gains / losses.replace(0, pd.NA)
    return 100 - (100 / (1 + rs))


def analyze(symbol="GC=F", timeframe="15m"):
    interval, period = TIMEFRAMES.get(timeframe, TIMEFRAMES["15m"])
    ticker = yf.Ticker(symbol)
    df = ticker.history(period=period, interval=interval, auto_adjust=False)
    if df is None or df.empty or len(df) < 60:
        raise RuntimeError("Market data unavailable or insufficient. Try again in a moment.")

    close = df["Close"]
    df["EMA9"] = close.ewm(span=9, adjust=False).mean()
    df["EMA21"] = close.ewm(span=21, adjust=False).mean()
    df["EMA50"] = close.ewm(span=50, adjust=False).mean()
    df["RSI"] = rsi(close)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["MACD"] = ema12 - ema26
    df["MACDSignal"] = df["MACD"].ewm(span=9, adjust=False).mean()
    prev_close = close.shift(1)
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - prev_close).abs(),
        (df["Low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    last = df.iloc[-1]

    checks_long = [
        last.EMA9 > last.EMA21,
        last.Close > last.EMA50,
        last.MACD > last.MACDSignal,
        50 <= last.RSI <= 70,
    ]
    checks_short = [
        last.EMA9 < last.EMA21,
        last.Close < last.EMA50,
        last.MACD < last.MACDSignal,
        30 <= last.RSI <= 50,
    ]
    long_count, short_count = sum(checks_long), sum(checks_short)

    side, strength, reason = "WAIT", 0, "Mixed indicators — wait for confirmation"
    entry = float(last.Close)
    atr = float(last.ATR)
    if long_count >= 3 and long_count > short_count:
        side, strength = "LONG", round(long_count / 4 * 100)
        reason = "Bullish conditions confirmed by multiple indicators"
    elif short_count >= 3 and short_count > long_count:
        side, strength = "SHORT", round(short_count / 4 * 100)
        reason = "Bearish conditions confirmed by multiple indicators"

    sl = tp1 = tp2 = None
    if side == "LONG":
        sl = entry - 1.5 * atr
        tp1 = entry + 1.0 * (entry - sl)
        tp2 = entry + 2.0 * (entry - sl)
    elif side == "SHORT":
        sl = entry + 1.5 * atr
        tp1 = entry - 1.0 * (sl - entry)
        tp2 = entry - 2.0 * (sl - entry)

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "signal": side,
        "strength": strength,
        "reason": reason,
        "entry": entry,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "rsi": float(last.RSI),
        "ema9": float(last.EMA9),
        "ema21": float(last.EMA21),
        "ema50": float(last.EMA50),
        "macd": float(last.MACD),
        "macd_signal": float(last.MACDSignal),
        "atr": atr,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "data_note": "GC=F gold futures proxy; feed may be delayed and is not broker execution pricing.",
        "checks": {"long": long_count, "short": short_count},
    }


@app.route("/")
def home():
    return render_template("index.html")



@app.route("/api/signal")
def signal_api():
    symbol = request.args.get("symbol", "GC=F")
    timeframe = request.args.get("tf", "15m")
    if timeframe not in TIMEFRAMES:
        return jsonify({"error": "Invalid timeframe"}), 400
    # Keep symbol input restricted to common Yahoo Finance tickers.
    if not symbol or len(symbol) > 20 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789=.-^_" for c in symbol):
        return jsonify({"error": "Invalid symbol"}), 400
    try:
        return jsonify(analyze(symbol, timeframe))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 503


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
