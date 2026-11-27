# Signal Bot Panel

Crypto ke liye LONG / SHORT signal bot. Entry, Stop Loss aur 3 Take Profit levels deta hai.
Web panel hai, **koi login nahi**. Data Binance (fallback Bybit) ke public API se aata hai, API key ki zarurat nahi.

## Railway par deploy karne ke steps
1. GitHub par naya repository banao aur is folder ki saari files upload karo.
2. https://railway.app par jao, **New Project → Deploy from GitHub repo** → apni repo select karo.
3. Deploy hone ke baad service me **Settings → Networking → Generate Domain** dabao.
4. Domain kholo, panel ready hai.

## Optional settings (Railway → Variables)
| Variable | Default | Matlab |
|---|---|---|
| SYMBOLS | BTCUSDT,ETHUSDT,... | Coins ki list (comma se alag) |
| REFRESH_SECONDS | 60 | Kitni der baad scan ho |
| ATR_SL_MULT | 1.5 | SL ki doori (ATR x). Zyada = door SL |
| MIN_SCORE | 3 | Signal ke liye minimum score. Zyada = kam lekin strong signals |

## Strategy
EMA 20/50/200 trend, RSI, MACD, Volume ka score. Score +3 ya zyada = LONG, -3 ya kam = SHORT.
SL = ATR x 1.5. TP1/TP2/TP3 = 1.5R / 2.5R / 4R. Sirf band ho chuki candle use hoti hai.

## Local run
    pip install -r requirements.txt
    uvicorn main:app --reload
