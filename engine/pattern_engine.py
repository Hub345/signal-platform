# engine/pattern_engine.py
# ── Pattern Detection + Dynamic Confidence ────────────────────────────────────
# SOURCE: Extracted UNCHANGED from trader.py (detect_support_resistance,
#         detect_candlestick_patterns, dynamic_indicator_adjustment)
# CHANGE: Zero modifications to pattern or confidence logic.
# ──────────────────────────────────────────────────────────────────────────────

import pandas as pd
import numpy as np


def detect_support_resistance(df: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    df = df.copy()
    if "high" in df.columns and "low" in df.columns:
        df["resistance"] = df["high"].rolling(window, center=True, min_periods=1).max()
        df["support"]    = df["low"].rolling(window, center=True, min_periods=1).min()
    else:
        df["resistance"] = np.nan
        df["support"]    = np.nan
    return df


def detect_candlestick_patterns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["pattern"] = None
    if df.empty:
        return df

    for i in range(len(df)):
        c    = df.iloc[i]
        body = abs(c["close"] - c["open"])
        rng  = c["high"] - c["low"] if (c["high"] - c["low"]) != 0 else 1e-9
        if body <= 0.1 * rng:
            df.at[i, "pattern"] = "Doji"
        upper = c["high"] - max(c["open"], c["close"])
        lower = min(c["open"], c["close"]) - c["low"]
        if lower > 2 * body and upper < body:
            df.at[i, "pattern"] = "Hammer"
        elif upper > 2 * body and lower < body:
            df.at[i, "pattern"] = "Shooting Star"

    for i in range(1, len(df)):
        prev = df.iloc[i-1]
        curr = df.iloc[i]
        if (prev["close"] < prev["open"] and curr["close"] > curr["open"]
                and curr["close"] > prev["open"] and curr["open"] < prev["close"]):
            df.at[i, "pattern"] = "Bullish Engulfing"
        if (prev["close"] > prev["open"] and curr["close"] < curr["open"]
                and curr["open"] > prev["close"] and curr["close"] < prev["open"]):
            df.at[i, "pattern"] = "Bearish Engulfing"

    if len(df) >= 5:
        for i in range(2, len(df)-2):
            s = df.iloc[i-2:i+3]
            if (s["low"].iloc[0] > s["low"].iloc[2] < s["low"].iloc[4]
                    and s["high"].iloc[2] < s["high"].iloc[0]):
                df.at[i, "pattern"] = "W Pattern"
            if (s["high"].iloc[0] < s["high"].iloc[2] > s["high"].iloc[4]
                    and s["low"].iloc[2] > s["low"].iloc[0]):
                df.at[i, "pattern"] = "M Pattern"

    if len(df) >= 3:
        for i in range(2, len(df)):
            c1, c2, c3 = df.iloc[i-2], df.iloc[i-1], df.iloc[i]
            if (c1["close"] > c1["open"] and c2["close"] > c2["open"] and c3["close"] > c3["open"]
                    and c2["close"] > c1["close"] and c3["close"] > c2["close"]):
                df.at[i, "pattern"] = "Three White Soldiers"
            if (c1["close"] < c1["open"] and c2["close"] < c2["open"] and c3["close"] < c3["open"]
                    and c2["close"] < c1["close"] and c3["close"] < c2["close"]):
                df.at[i, "pattern"] = "Three Black Crows"
    return df


BULLISH_PATTERNS = ["Hammer", "W Pattern", "Bullish Engulfing", "Three White Soldiers", "Morning Star"]
BEARISH_PATTERNS = ["Shooting Star", "M Pattern", "Bearish Engulfing", "Three Black Crows", "Evening Star"]


def dynamic_indicator_adjustment(last_row: dict) -> float:
    """
    SOURCE: Extracted UNCHANGED from trader.py dynamic_indicator_adjustment()
    Returns a delta in [-1, 1] that is added to the raw model probability.
    """
    delta = 0.0
    if last_row is None:
        return 0.0

    pat = last_row.get("pattern")

    if pat in BULLISH_PATTERNS:
        if last_row.get("close", 0) <= last_row.get("support", 1e9) and last_row.get("RSI", 50) < 40:
            delta += 0.25
        elif last_row.get("RSI", 50) < 50:
            delta += 0.12

    if pat in BEARISH_PATTERNS:
        if last_row.get("close", 0) >= last_row.get("resistance", -1e9) and last_row.get("RSI", 50) > 60:
            delta -= 0.25
        elif last_row.get("RSI", 50) > 50:
            delta -= 0.12

    if last_row.get("MACD", 0) > last_row.get("Signal", 0) and last_row.get("RSI", 50) < 50:
        delta += 0.07
    elif last_row.get("MACD", 0) < last_row.get("Signal", 0) and last_row.get("RSI", 50) > 50:
        delta -= 0.07

    if "BBU" in last_row and "BBL" in last_row:
        if last_row.get("close", 0) > last_row.get("BBU", 1e9):
            delta -= 0.05
        elif last_row.get("close", 0) < last_row.get("BBL", -1e9):
            delta += 0.05

    return max(-1.0, min(1.0, delta))
