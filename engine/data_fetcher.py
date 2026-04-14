# engine/data_fetcher.py
# ── Market Data Fetcher ────────────────────────────────────────────────────────
# Replaces: Playwright + OpenCV canvas scraping from Olymp Trade
# Uses:     Binance public REST API (no API key needed for OHLCV klines)
#           Falls back to yfinance for non-crypto symbols
# ──────────────────────────────────────────────────────────────────────────────

import requests
import pandas as pd
from datetime import datetime


BINANCE_BASE = "https://api.binance.com/api/v3"

INTERVAL_MAP = {
    "5s":  "5s",
    "1m":  "1m",
    "3m":  "3m",
    "5m":  "5m",
    "15m": "15m",
    "30m": "30m",
    "1h":  "1h",
    "4h":  "4h",
    "1d":  "1d",
}


def fetch_ohlcv_binance(symbol: str, interval: str = "1m", limit: int = 200) -> pd.DataFrame:
    """
    Fetch OHLCV candles from Binance.
    symbol   : e.g. "BTCUSDT", "ETHUSDT"
    interval : "1m", "5m", "15m", "1h", "4h", "1d"
    limit    : number of candles (max 1000)

    Returns DataFrame with columns: time, open, high, low, close, volume
    """
    url = f"{BINANCE_BASE}/klines"
    params = {
        "symbol":   symbol.upper(),
        "interval": INTERVAL_MAP.get(interval, "1m"),
        "limit":    min(limit, 1000),
    }
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    raw = resp.json()

    df = pd.DataFrame(raw, columns=[
        "time","open","high","low","close","volume",
        "close_time","quote_volume","trades",
        "taker_buy_base","taker_buy_quote","ignore"
    ])
    df = df[["time","open","high","low","close","volume"]].copy()
    df["time"]   = pd.to_datetime(df["time"], unit="ms")
    for col in ["open","high","low","close","volume"]:
        df[col] = df[col].astype(float)

    return df.reset_index(drop=True)


def fetch_ohlcv(symbol: str, interval: str = "1m", limit: int = 200) -> pd.DataFrame:
    """
    Universal fetch — tries Binance first, falls back to yfinance.
    """
    try:
        return fetch_ohlcv_binance(symbol, interval, limit)
    except Exception as e:
        print(f"[DataFetcher] Binance failed ({e}), trying yfinance...")
        try:
            import yfinance as yf
            yf_interval_map = {
                "1m": "1m", "5m": "5m", "15m": "15m",
                "30m": "30m", "1h": "1h", "4h": "1h", "1d": "1d"
            }
            ticker = yf.Ticker(symbol)
            hist   = ticker.history(period="1d", interval=yf_interval_map.get(interval, "1m"))
            hist   = hist.reset_index()
            hist.columns = [c.lower() for c in hist.columns]
            hist   = hist.rename(columns={"datetime": "time", "date": "time"})
            return hist[["time","open","high","low","close","volume"]].tail(limit).reset_index(drop=True)
        except Exception as e2:
            raise RuntimeError(f"All data sources failed. Binance: {e}. yfinance: {e2}")
