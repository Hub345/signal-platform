# telegram_bot/bot.py
# ── Telegram Signal Delivery Bot ──────────────────────────────────────────────
# Commands:
#   /start       → welcome + register
#   /signal BTC  → get signal for BTCUSDT
#   /signals     → batch signals for all accessible assets
#   /dashboard   → your stats
#   /upgrade     → info on premium tier
# ──────────────────────────────────────────────────────────────────────────────

import os
import sys
import requests
from pathlib import Path

# python-telegram-bot v20+
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler, filters
)

# ── Config ────────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
API_BASE       = os.getenv("PLATFORM_API_URL",   "http://localhost:8000")

# user_id → JWT token map (in production store in DB)
user_tokens: dict[int, str] = {}


# ── API helpers ───────────────────────────────────────────────────────────────

def api_register(email: str, password: str) -> dict:
    r = requests.post(f"{API_BASE}/users/register", json={"email": email, "password": password})
    return r.json()

def api_login(email: str, password: str) -> dict:
    r = requests.post(f"{API_BASE}/users/login", json={"email": email, "password": password})
    return r.json()

def api_signal(token: str, asset: str) -> dict:
    r = requests.get(
        f"{API_BASE}/signals/{asset}",
        headers={"Authorization": f"Bearer {token}"}
    )
    return r.json()

def api_batch(token: str) -> list:
    r = requests.get(
        f"{API_BASE}/signals/batch/all",
        headers={"Authorization": f"Bearer {token}"}
    )
    return r.json()

def api_dashboard(token: str) -> dict:
    r = requests.get(
        f"{API_BASE}/dashboard",
        headers={"Authorization": f"Bearer {token}"}
    )
    return r.json()


# ── Signal formatter ──────────────────────────────────────────────────────────

def format_signal(sig: dict) -> str:
    emoji = "🟢" if sig.get("signal") == "BUY" else "🔴"
    conf  = sig.get("confidence", 0)
    stars = "⭐" * (1 + int(conf * 4))
    risk_emoji = {"LOW": "🟩", "MEDIUM": "🟨", "HIGH": "🟥"}.get(sig.get("risk_level",""), "⬜")

    lines = [
        f"{emoji} *{sig.get('asset')}* — {sig.get('signal')} ({sig.get('direction')})",
        f"💯 Confidence: `{conf:.1%}` {stars}",
        f"💰 Price: `{sig.get('price')}`",
        f"⏱ Timeframe: `{sig.get('timeframe')}` | Expiry: `{sig.get('expiry')}`",
        f"{risk_emoji} Risk: `{sig.get('risk_level')}`",
    ]
    if sig.get("pattern"):
        lines.append(f"🕯 Pattern: `{sig.get('pattern')}`")

    ind = sig.get("indicators", {})
    if ind:
        lines.append(
            f"📊 RSI: `{ind.get('RSI')}` | MACD: `{ind.get('MACD')}`"
        )
    lines.append(f"⏰ `{sig.get('generated_at','')[:19]} UTC`")
    return "\n".join(lines)


# ── Command handlers ──────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Welcome to the *Signal Platform Bot*!\n\n"
        "Commands:\n"
        "/login email password — authenticate\n"
        "/signal BTCUSDT — get a signal\n"
        "/signals — all signals\n"
        "/dashboard — your stats\n"
        "/upgrade — go premium\n\n"
        "_This is an independent AI signal platform — no broker required._",
        parse_mode="Markdown"
    )

async def cmd_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if len(args) != 2:
        await update.message.reply_text("Usage: /login email password")
        return
    email, password = args
    try:
        res = api_login(email, password)
        if "token" in res:
            user_tokens[update.effective_user.id] = res["token"]
            await update.message.reply_text(
                f"✅ Logged in! Tier: *{res.get('tier','free')}*", parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(f"❌ Login failed: {res.get('detail','unknown error')}")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

async def cmd_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    token = user_tokens.get(update.effective_user.id)
    if not token:
        await update.message.reply_text("Please /login first.")
        return
    asset = (context.args[0].upper() if context.args else "BTCUSDT")
    await update.message.reply_text(f"⏳ Fetching signal for {asset}...")
    try:
        sig = api_signal(token, asset)
        if "detail" in sig:
            await update.message.reply_text(f"❌ {sig['detail']}")
        else:
            await update.message.reply_text(format_signal(sig), parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

async def cmd_signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    token = user_tokens.get(update.effective_user.id)
    if not token:
        await update.message.reply_text("Please /login first.")
        return
    await update.message.reply_text("⏳ Fetching all signals...")
    try:
        sigs = api_batch(token)
        if not sigs:
            await update.message.reply_text("No signals available.")
            return
        for sig in sigs[:5]:
            if "error" not in sig:
                await update.message.reply_text(format_signal(sig), parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

async def cmd_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    token = user_tokens.get(update.effective_user.id)
    if not token:
        await update.message.reply_text("Please /login first.")
        return
    try:
        data  = api_dashboard(token)
        stats = data.get("stats", {})
        msg = (
            f"📊 *Your Dashboard*\n\n"
            f"Tier: *{data['user']['tier']}*\n"
            f"Total signals: `{stats.get('total', 0)}`\n"
            f"Wins: `{stats.get('wins', 0)}` | Losses: `{stats.get('losses', 0)}`\n"
            f"Win rate: `{stats.get('win_rate', 0)}%`"
        )
        await update.message.reply_text(msg, parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

async def cmd_upgrade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "⭐ *Premium Tier*\n\n"
        "Unlock:\n"
        "• All assets (BNB, SOL, XRP, ADA, DOGE, MATIC)\n"
        "• XGBoost Pro strategy\n"
        "• Priority signal delivery\n\n"
        "Visit the web dashboard to subscribe.",
        parse_mode="Markdown"
    )


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if TELEGRAM_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN":
        print("❌ Set TELEGRAM_BOT_TOKEN environment variable first.")
        return

    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start",     cmd_start))
    app.add_handler(CommandHandler("login",     cmd_login))
    app.add_handler(CommandHandler("signal",    cmd_signal))
    app.add_handler(CommandHandler("signals",   cmd_signals))
    app.add_handler(CommandHandler("dashboard", cmd_dashboard))
    app.add_handler(CommandHandler("upgrade",   cmd_upgrade))

    print("🤖 Telegram bot running...")
    app.run_polling()

if __name__ == "__main__":
    main()
