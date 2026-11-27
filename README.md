# Gold Signal Desk — Railway deployable

A no-login web dashboard for indicator-based LONG/SHORT/WAIT signals. It shows an indicative entry, ATR-based stop, TP1/TP2, RSI, EMAs, MACD and signal confirmation score. It is **not** an auto-trading bot and does not place orders.


## Market data
- Default: `GC=F` (Gold Futures) via Yahoo Finance; this is a proxy, not broker XAUUSD execution pricing.
- Optional symbols in UI: XAU/USD reference, EUR/USD, GBP/USD, BTC/USD.
- Data availability, intervals and delay vary by provider. Treat data as potentially delayed.

## Deploy on Railway via GitHub
1. Download and unzip this project.
2. Create a GitHub repository, e.g. `gold-signal-desk`.
3. Upload all files and folders from this project into the repository root (`main.py`, `requirements.txt`, `Procfile`, `railway.json`, `templates/`).
4. In Railway, choose **New Project → Deploy from GitHub Repo** and select your repository.
5. Railway should detect Python/Nixpacks. The start command is also specified in `railway.json`/`Procfile` as `python main.py`.
6. In Railway service settings, generate a public domain.
7. Open that domain; the dashboard should load without any login.


## Run locally
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```
Then open http://127.0.0.1:8080

## Signal rules (simple and transparent)
- LONG: at least 3 of 4 bullish checks: EMA9>EMA21, close>EMA50, MACD>signal, RSI 50–70.
- SHORT: at least 3 of 4 bearish checks: EMA9<EMA21, close<EMA50, MACD<signal, RSI 30–50.
- Otherwise WAIT.
- SL is 1.5 ATR away; TP1 at 1R; TP2 at 2R.
- The “confirmation score” is a count of checks, **not a win probability**.

## Safety
This is educational signal software, not financial advice. Signals can fail; no strategy guarantees accuracy. Confirm current price and trade levels on your broker before acting. Do not connect broker credentials or enable automatic order execution with this project.
