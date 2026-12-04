"""
This is a very simple GitHub notify bot that runs on FastAPI.
Push, check suite and check run messages are sent in greater detail.
You'll need an ngrok server to run it, too.

It's also relatively secure as the bot only responds and sends to ALLOWED_CHAT_IDS and
ALLOWED_USER_IDS as configured in your .env, so users are allowed to be curious :)
"""

import os
import json
import hmac
import hashlib
import logging
from typing import Optional, Set

import httpx
from fastapi import FastAPI, HTTPException, Request
from dotenv import load_dotenv

load_dotenv()


def parse_int_set(value: str) -> Set[int]:
    return {
        int(item.strip())
        for item in value.split(",")
        if item.strip()
    }


TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
SECRET = os.getenv("GITHUB_SECRET", "").strip()

ALLOWED_CHAT_IDS: Set[int] = parse_int_set(os.getenv("ALLOWED_CHAT_IDS", ""))
ALLOWED_USER_IDS: Set[int] = parse_int_set(os.getenv("ALLOWED_USER_IDS", ""))

BOT_USERNAME: Optional[str] = None

if not TOKEN or not SECRET or not ALLOWED_CHAT_IDS:
    raise ValueError("Missing required environment variables")

TG_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

EMOJIS = {
    "push": "🚀",
    "pull_request": "🔀",
    "issues": "🐛",
    "issue_comment": "💬",
    "pull_request_review": "👀",
    "release": "📦",
    "fork": "🍴",
    "watch": "⭐",
    "check_suite": "🧪",
    "check_run": "✅",
}


def escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def verify_github_signature(body: bytes, signature_header: Optional[str]) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected = hmac.new(
        SECRET.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    received = signature_header.removeprefix("sha256=")
    return hmac.compare_digest(expected, received)


async def send_telegram(message: str, chat_id: int) -> None:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                TG_URL,
                json={
                    "chat_id": chat_id,
                    "text": message,
                    "parse_mode": "HTML",
                },
            )

            if response.status_code != 200:
                logger.error(f"Telegram error: {response.text}")

    except Exception as error:
        logger.error(f"Telegram send failed: {error}")


@app.on_event("startup")
async def load_bot_info() -> None:
    global BOT_USERNAME

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"https://api.telegram.org/bot{TOKEN}/getMe"
            )
            data = response.json()

            if data.get("ok"):
                BOT_USERNAME = data["result"]["username"]
                logger.info(f"Bot username loaded: @{BOT_USERNAME}")

    except Exception as error:
        logger.error(f"Failed to load bot info: {error}")


@app.post("/webhook/github")
async def github_webhook(request: Request):
    event = request.headers.get("X-GitHub-Event", "unknown")
    signature = request.headers.get("X-Hub-Signature-256")

    try:
        body = await request.body()

        if not body:
            logger.warning("Empty GitHub payload received")
            return {"status": "empty payload"}

        if not verify_github_signature(body, signature):
            raise HTTPException(status_code=403, detail="Invalid signature")

        payload = json.loads(body.decode("utf-8"))

    except json.JSONDecodeError:
        logger.error("Invalid JSON from GitHub")
        return {"status": "invalid json"}

    except HTTPException:
        raise

    except Exception as error:
        logger.error(f"GitHub webhook error: {error}")
        return {"status": "error"}

    repo = payload.get("repository", {}).get("full_name", "unknown repo")
    emoji = EMOJIS.get(event, "📢")

    message = (
        f"{emoji} <b>{escape_html(event.upper())}</b>\n"
        f"Repo: {escape_html(repo)}"
    )

    if event == "push":
        ref = payload.get("ref", "unknown ref")
        branch = ref.removeprefix("refs/heads/")
        pusher_name = payload.get("pusher", {}).get("name", "Unknown pusher")
        commits = payload.get("commits", [])

        message += f"\nBranch: {escape_html(branch)}"
        message += f"\nPushed by: {escape_html(pusher_name)}"

        if commits:
            message += f"\n\n<b>Commits ({len(commits)}):</b>"

            for commit in commits:
                commit_message = commit.get("message", "No commit message")
                author_name = commit.get("author", {}).get("name", "Unknown author")
                first_line = commit_message.splitlines()[0]

                message += (
                    f"\n• <b>{escape_html(author_name)}</b>: "
                    f"{escape_html(first_line)}"
                )
        else:
            message += "\nNo commits included in this push."

    elif event == "check_suite":
        if payload.get("action") != "completed":
            return {"status": "ignored"}

        suite = payload.get("check_suite", {})
        conclusion = suite.get("conclusion") or ""

        if conclusion not in ("success", "failure"):
            return {"status": "ignored"}

        branch = suite.get("head_branch") or "unknown branch"
        sha = suite.get("head_sha") or ""

        message += (
            f"\nBranch: {escape_html(branch)}\n"
            f"Result: <b>{escape_html(conclusion.upper())}</b>\n"
            f"Commit: <code>{escape_html(sha[:7])}</code>"
        )

    elif event == "check_run":
        if payload.get("action") != "completed":
            return {"status": "ignored"}

        run = payload.get("check_run", {})
        name = run.get("name", "Unknown check")
        conclusion = run.get("conclusion", "unknown")

        message += (
            f"\nCheck: <b>{escape_html(name)}</b>\n"
            f"Result: <b>{escape_html(conclusion.upper())}</b>"
        )

    for chat_id in ALLOWED_CHAT_IDS:
        await send_telegram(message, chat_id)

    return {"status": "ok"}


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    try:
        data = await request.json()
    except Exception:
        return {"status": "invalid json"}

    message = data.get("message") or data.get("edited_message")

    if not message:
        return {"status": "no message"}

    chat_id = message["chat"]["id"]
    user_id = message["from"]["id"]
    text = message.get("text", "") or ""
    chat_type = message["chat"]["type"]

    logger.info(f"Message: {text} | Chat: {chat_id} | User: {user_id}")

    if chat_type == "private" and user_id not in ALLOWED_USER_IDS:
        await send_telegram("⛔ Not authorised.", chat_id)
        return {"status": "blocked user"}

    if chat_type in ("group", "supergroup") and chat_id not in ALLOWED_CHAT_IDS:
        await send_telegram("⛔ Not authorised.", chat_id)
        return {"status": "blocked chat"}

    text_lower = text.lower()
    is_alive = "alive" in text_lower

    is_mention = False
    if BOT_USERNAME:
        is_mention = f"@{BOT_USERNAME.lower()}" in text_lower

    is_reply = message.get("reply_to_message") is not None

    if is_alive and (is_mention or is_reply):
        await send_telegram("Yes, I'm alive and well!", chat_id)
        return {"status": "alive responded"}

    return {"status": "ignored"}


@app.get("/")
async def root():
    return {"status": "running"}
