# api/main.py
from __future__ import annotations
import os, sys, datetime, uuid, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sqlite3

DB_PATH    = Path(__file__).parent / "platform.db"
MODEL_PATH = ROOT / "model" / "xgb_model.joblib"
FRONTEND   = ROOT / "frontend"

_engine = None
def get_engine():
    global _engine
    if _engine is None:
        from engine.signal_engine import SignalEngine
        _engine = SignalEngine(model_path=MODEL_PATH)
    return _engine

def init_db():
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL, tier TEXT DEFAULT 'free', created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS signals (
        id TEXT PRIMARY KEY, user_id TEXT, asset TEXT, signal TEXT,
        direction TEXT, confidence REAL, pattern TEXT, price REAL,
        timeframe TEXT, risk_level TEXT, result TEXT DEFAULT NULL, generated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS strategies (
        id TEXT PRIMARY KEY, name TEXT, description TEXT,
        tier TEXT DEFAULT 'free', win_rate REAL DEFAULT 0.0,
        total_signals INTEGER DEFAULT 0, active INTEGER DEFAULT 1
    );
    """)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM strategies")
    if cur.fetchone()[0] == 0:
        con.executemany("INSERT INTO strategies VALUES (?,?,?,?,?,?,?)", [
            ("xgb_v1","XGBoost Core","XGBoost ML with RSI, MACD, Bollinger Bands, ATR, 10 candlestick patterns.","free",0.0,0,1),
            ("xgb_premium","XGBoost Pro","XGBoost Core + dynamic S/R confidence boost + W/M pattern overlay.","premium",0.0,0,1),
        ])
    con.commit(); con.close()

def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

SECRET = os.getenv("TOKEN_SECRET","change_me_in_production")
def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def make_token(uid): return hashlib.sha256(f"{uid}:{SECRET}".encode()).hexdigest()

def verify_token(authorization: str = Header(default="")) -> dict:
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(401, "Missing or invalid auth token")
    token = parts[1]
    con = get_db()
    for row in con.execute("SELECT id, email, tier FROM users"):
        if make_token(row["id"]) == token:
            con.close(); return dict(row)
    con.close()
    raise HTTPException(401, "Invalid token")

class RegisterRequest(BaseModel):
    email: str; password: str

class LoginRequest(BaseModel):
    email: str; password: str

class SubscribeRequest(BaseModel):
    tier: str

app = FastAPI(title="Signal Platform API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    init_db()
    print(f"[API] DB ready | ROOT: {ROOT}")

@app.get("/")
def root():
    return {"message": "Signal Platform API running", "version": "1.0.0"}

@app.get("/health")
def health():
    return {"status": "ok", "timestamp": datetime.datetime.utcnow().isoformat()}

if FRONTEND.exists():
    app.mount("/app", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")

@app.post("/users/register")
def register(req: RegisterRequest):
    uid = str(uuid.uuid4())
    con = get_db()
    try:
        con.execute("INSERT INTO users VALUES (?,?,?,?,?)",
            (uid, req.email, hash_pw(req.password), "free", datetime.datetime.utcnow().isoformat()))
        con.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Email already registered")
    finally:
        con.close()
    return {"user_id": uid, "token": make_token(uid), "tier": "free"}

@app.post("/users/login")
def login(req: LoginRequest):
    con = get_db()
    row = con.execute("SELECT id, tier FROM users WHERE email=? AND password=?",
        (req.email, hash_pw(req.password))).fetchone()
    con.close()
    if not row: raise HTTPException(401, "Invalid credentials")
    return {"user_id": row["id"], "token": make_token(row["id"]), "tier": row["tier"]}

@app.post("/subscribe")
def subscribe(req: SubscribeRequest, user: dict = Depends(verify_token)):
    if req.tier not in ("free","premium"): raise HTTPException(400, "Invalid tier")
    con = get_db()
    con.execute("UPDATE users SET tier=? WHERE id=?", (req.tier, user["id"]))
    con.commit(); con.close()
    return {"status": "ok", "tier": req.tier}

@app.get("/strategies")
def list_strategies(user: dict = Depends(verify_token)):
    con = get_db()
    rows = con.execute("SELECT id,name,description,tier,win_rate,total_signals FROM strategies WHERE active=1").fetchall()
    con.close()
    return [{"id":r["id"],"name":r["name"],"description":r["description"],"tier":r["tier"],
             "win_rate":r["win_rate"],"total_signals":r["total_signals"],
             "accessible": user["tier"]=="premium" or r["tier"]=="free"} for r in rows]

FREE_ASSETS    = ["BTCUSDT","ETHUSDT"]
PREMIUM_ASSETS = ["BNBUSDT","SOLUSDT","XRPUSDT","ADAUSDT","DOGEUSDT","MATICUSDT"]

@app.get("/signals/{asset}")
def get_signal(asset: str, interval: str = "1m", user: dict = Depends(verify_token)):
    asset = asset.upper()
    if asset in PREMIUM_ASSETS and user["tier"] != "premium":
        raise HTTPException(403, "Premium subscription required for this asset")
    try:
        signal = get_engine().generate_signal(asset, interval=interval)
    except Exception as e:
        raise HTTPException(500, str(e))
    if signal is None: raise HTTPException(503, "Could not generate signal (insufficient data)")
    sig = signal.to_dict()
    sid = str(uuid.uuid4())
    con = get_db()
    con.execute("INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, user["id"], asset, sig["signal"], sig["direction"], sig["confidence"],
         sig["pattern"], sig["price"], sig["timeframe"], sig["risk_level"], None, sig["generated_at"]))
    con.execute("UPDATE strategies SET total_signals=total_signals+1 WHERE id=?", (sig["strategy_id"],))
    con.commit(); con.close()
    return sig

@app.get("/signals/batch/all")
def batch_signals(interval: str = "1m", user: dict = Depends(verify_token)):
    assets = FREE_ASSETS if user["tier"] == "free" else FREE_ASSETS + PREMIUM_ASSETS
    engine = get_engine(); out = []
    for asset in assets:
        try:
            s = engine.generate_signal(asset, interval=interval)
            out.append(s.to_dict() if s else {"asset": asset, "error": "no signal"})
        except Exception as e:
            out.append({"asset": asset, "error": str(e)})
    return out

@app.get("/dashboard")
def dashboard(user: dict = Depends(verify_token)):
    con = get_db()
    rows = con.execute(
        "SELECT asset,signal,confidence,pattern,price,risk_level,result,generated_at "
        "FROM signals WHERE user_id=? ORDER BY generated_at DESC LIMIT 50", (user["id"],)
    ).fetchall()
    con.close()
    signals = [dict(r) for r in rows]
    total = len(signals)
    wins  = sum(1 for s in signals if s["result"] == "WIN")
    losses= sum(1 for s in signals if s["result"] == "LOSS")
    return {
        "user":   {"email": user["email"], "tier": user["tier"]},
        "stats":  {"total": total, "wins": wins, "losses": losses,
                   "win_rate": round(wins / max(total,1) * 100, 1)},
        "recent_signals": signals,
    }
