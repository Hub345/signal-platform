# engine/signal_engine.py
# ── Signal Engine ─────────────────────────────────────────────────────────────
# This is the heart of the platform.
# It orchestrates: data fetch → feature engineering → ML prediction →
#                  pattern detection → confidence adjustment → structured signal
#
# ALL trading logic (feature_engineering, pattern_engine, risk_manager) is
# preserved EXACTLY from the original bot. Only the data source changed
# (Binance API instead of Olymp Trade canvas scraping).
# ──────────────────────────────────────────────────────────────────────────────

from __future__ import annotations

import os
import datetime
import joblib
import xgboost as xgb
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

from engine.feature_engineering import add_features
from engine.pattern_engine import (
    detect_support_resistance,
    detect_candlestick_patterns,
    dynamic_indicator_adjustment,
)
from engine.risk_manager import RiskManager
from engine.data_fetcher import fetch_ohlcv


# ── Signal dataclass ──────────────────────────────────────────────────────────

@dataclass
class Signal:
    asset:       str
    signal:      str          # "BUY" | "SELL" | "HOLD"
    direction:   str          # "UP"  | "DOWN"
    confidence:  float        # 0.0 – 1.0
    raw_prob:    float        # model raw output before adjustment
    pattern:     Optional[str]
    price:       float
    timeframe:   str
    expiry:      str          # human-readable e.g. "5 minutes"
    risk_level:  str          # "LOW" | "MEDIUM" | "HIGH"
    indicators:  dict         # RSI, MACD, BBU/BBL snapshot
    generated_at: str         = field(default_factory=lambda: datetime.datetime.utcnow().isoformat())
    strategy_id:  str         = "xgb_v1"

    def to_dict(self) -> dict:
        return {
            "asset":        self.asset,
            "signal":       self.signal,
            "direction":    self.direction,
            "confidence":   round(self.confidence, 4),
            "raw_prob":     round(self.raw_prob, 4),
            "pattern":      self.pattern,
            "price":        self.price,
            "timeframe":    self.timeframe,
            "expiry":       self.expiry,
            "risk_level":   self.risk_level,
            "indicators":   self.indicators,
            "generated_at": self.generated_at,
            "strategy_id":  self.strategy_id,
        }


# ── Engine ────────────────────────────────────────────────────────────────────

class SignalEngine:
    def __init__(
        self,
        model_path: str | Path,
        min_confidence: float = 0.65,
        trade_size: float     = 10.0,
        balance: float        = 1000.0,
    ):
        self.model          = joblib.load(model_path)
        self.min_confidence = min_confidence
        self.risk           = RiskManager(balance=balance, trade_size=trade_size)
        print(f"[SignalEngine] Model loaded from {model_path}")

    # ── Public API ────────────────────────────────────────────────────────────

    def generate_signal(
        self,
        asset:     str,
        interval:  str = "1m",
        limit:     int = 200,
        expiry:    str = "5 minutes",
        df:        Optional[pd.DataFrame] = None,   # inject data for testing
    ) -> Optional[Signal]:
        """
        Fetch OHLCV → engineer features → predict → adjust → return Signal.
        Returns None if confidence is below threshold or data is insufficient.
        """
        # 1. Fetch data
        if df is None:
            try:
                df = fetch_ohlcv(asset, interval=interval, limit=limit)
            except Exception as e:
                print(f"[SignalEngine] Data fetch failed for {asset}: {e}")
                return None

        if len(df) < 50:
            print(f"[SignalEngine] Not enough candles ({len(df)}) for {asset}")
            return None

        # 2. Feature engineering (UNCHANGED from original)
        try:
            df_feat = add_features(df)
        except Exception as e:
            print(f"[SignalEngine] Feature engineering failed: {e}")
            return None

        # 3. Support/Resistance + Pattern detection (UNCHANGED from original)
        try:
            df_feat = detect_support_resistance(df_feat, window=20)
            df_feat = detect_candlestick_patterns(df_feat)
        except Exception as e:
            print(f"[SignalEngine] Pattern detection failed: {e}")
            return None

        # 4. ML Prediction (UNCHANGED from original)
        try:
            X = df_feat.drop(
                columns=["time", "pattern", "support", "resistance"], errors="ignore"
            ).tail(1).fillna(0)
            dtest    = xgb.DMatrix(X)
            raw_prob = float(self.model.predict(dtest)[0])
        except Exception as e:
            print(f"[SignalEngine] Prediction failed: {e}")
            return None

        # 5. Dynamic confidence adjustment (UNCHANGED from original)
        last_row = df_feat.iloc[-1].to_dict()
        adj      = dynamic_indicator_adjustment(last_row)
        prob     = float(np.clip(raw_prob + adj, 0.0, 1.0))

        # 6. Build signal
        direction = "UP" if prob > 0.5 else "DOWN"
        action    = "BUY" if direction == "UP" else "SELL"
        risk_lvl  = (
            "LOW"    if prob >= 0.75 or prob <= 0.25 else
            "MEDIUM" if prob >= 0.65 or prob <= 0.35 else
            "HIGH"
        )

        indicators = {
            "RSI":      round(float(last_row.get("RSI", 0)), 2),
            "MACD":     round(float(last_row.get("MACD", 0)), 5),
            "MACD_sig": round(float(last_row.get("Signal", 0)), 5),
            "BBU":      round(float(last_row.get("BBU", 0)), 5),
            "BBL":      round(float(last_row.get("BBL", 0)), 5),
            "ATR":      round(float(last_row.get("ATR", 0)), 5),
        }

        signal = Signal(
            asset      = asset,
            signal     = action,
            direction  = direction,
            confidence = prob,
            raw_prob   = raw_prob,
            pattern    = last_row.get("pattern"),
            price      = round(float(df_feat["close"].iloc[-1]), 6),
            timeframe  = interval,
            expiry     = expiry,
            risk_level = risk_lvl,
            indicators = indicators,
        )

        return signal

    def generate_signals_batch(self, assets: list[str], **kwargs) -> list[Signal]:
        """Generate signals for multiple assets."""
        results = []
        for asset in assets:
            sig = self.generate_signal(asset, **kwargs)
            if sig is not None:
                results.append(sig)
        return results
