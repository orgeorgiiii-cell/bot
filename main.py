import os
import sqlite3
import hashlib
from contextlib import contextmanager
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHANNEL_ID = os.environ.get("TELEGRAM_CHANNEL_ID", "@UPGENSchool")
PUBLISH_SECRET = os.environ.get("UPGEN_PUBLISH_SECRET", "")
DB_PATH = os.environ.get("DATABASE_PATH", "/app/data/upgen.sqlite3")

app = FastAPI(title="UPGEN Telegram Publisher", version="1.0.0")


class PublishRequest(BaseModel):
    post_id: str = Field(min_length=4, max_length=128)
    text: str = Field(min_length=1, max_length=4096)
    approved: bool
    parse_mode: Optional[str] = None


@contextmanager
def db():
    folder = os.path.dirname(DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS published (
                post_id TEXT PRIMARY KEY,
                text_hash TEXT NOT NULL,
                message_id INTEGER NOT NULL,
                published_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        yield conn
    finally:
        conn.close()


@app.get("/")
def home():
    return {"service": "UPGEN Telegram Publisher", "status": "online"}


@app.get("/health")
def health():
    return {
        "ok": True,
        "telegram_configured": bool(BOT_TOKEN),
        "publish_secret_configured": bool(PUBLISH_SECRET),
        "channel": CHANNEL_ID,
    }


@app.post("/publish")
async def publish(payload: PublishRequest, x_upgen_secret: str = Header(default="")):
    if not PUBLISH_SECRET or not BOT_TOKEN:
        raise HTTPException(status_code=503, detail="Service secrets are not configured")
    if not hashlib.sha256(x_upgen_secret.encode()).digest() == hashlib.sha256(PUBLISH_SECRET.encode()).digest():
        raise HTTPException(status_code=401, detail="Unauthorized")
    if payload.approved is not True:
        raise HTTPException(status_code=403, detail="Only explicitly approved posts can be published")

    text_hash = hashlib.sha256(payload.text.encode("utf-8")).hexdigest()
    with db() as conn:
        old = conn.execute(
            "SELECT text_hash, message_id FROM published WHERE post_id = ?",
            (payload.post_id,)
        ).fetchone()
        if old:
            if old[0] != text_hash:
                raise HTTPException(status_code=409, detail="post_id already used with different content")
            return {"ok": True, "duplicate": True, "message_id": old[1]}

        body = {"chat_id": CHANNEL_ID, "text": payload.text}
        if payload.parse_mode:
            if payload.parse_mode not in ("HTML", "Markdown", "MarkdownV2"):
                raise HTTPException(status_code=400, detail="Unsupported parse_mode")
            body["parse_mode"] = payload.parse_mode

        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json=body,
            )
        data = response.json()
        if response.status_code != 200 or not data.get("ok"):
            raise HTTPException(status_code=502, detail=f"Telegram API error: {data.get('description', 'unknown error')}")

        message_id = int(data["result"]["message_id"])
        conn.execute(
            "INSERT INTO published(post_id, text_hash, message_id) VALUES (?, ?, ?)",
            (payload.post_id, text_hash, message_id),
        )
        conn.commit()

    return {"ok": True, "duplicate": False, "message_id": message_id, "channel": CHANNEL_ID}
