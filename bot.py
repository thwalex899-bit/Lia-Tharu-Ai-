#!/usr/bin/env python3
"""
Telegram Auto-Reaction Bot
==========================

Features
  * Group / channel messages par message ke mood ke hisaab se reaction
    (30+ emoji pool, ek message par 1-3 reaction).
  * Hansne wala emoji sirf tab jab message sach mein mazak wala ho.
  * Channel-join verification gate: verified user hi bot ka "vote"
    (reaction) kisi bhi group/channel mein use kar sakta hai.
  * /start par channel link + username + Contact button.
  * Contact par: Channel Link : https://t.me/myra_ai16
                 User Name    : Samir_Eraxx

Run:  python3 bot.py
"""

from __future__ import annotations

import asyncio
import html as html_lib
import logging
import logging.handlers
import os
import random
import re
import socket
import time
from collections import deque
from pathlib import Path

from dotenv import load_dotenv
from telegram import (
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReactionTypeEmoji,
    Update,
)
from telegram.constants import ChatType, ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ai import SYSTEM_PROMPT, brain
from reactions import (
    ALL_EMOJIS,
    pick_media_reactions,
    pick_media_reply,
    pick_reaction_emoji_for_sticker,
    pick_reactions,
    pick_reply,
)
from storage import Store

# --------------------------------------------------------------------- config
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
OWNER_ID = _int("OWNER_ID", 0)

CHANNEL_ID = (os.getenv("CHANNEL_ID") or "").strip()
CHANNEL_USERNAME = (os.getenv("CHANNEL_USERNAME") or "@myra_ai16").strip()
CHANNEL_LINK = (os.getenv("CHANNEL_LINK") or "https://t.me/myra_ai16").strip()
OWNER_USERNAME = (os.getenv("OWNER_USERNAME") or "Samir_Eraxx").strip()

REACTIONS_PER_MESSAGE = _int("REACTIONS_PER_MESSAGE", 2)
MAX_REACTIONS = _int("MAX_REACTIONS", 3)
REACT_DELAY_MIN = _float("REACT_DELAY_MIN", 0.6)
REACT_DELAY_MAX = _float("REACT_DELAY_MAX", 2.2)
DB_PATH = BASE_DIR / (os.getenv("DB_PATH") or "data/bot.db")

# Triple mode: Message 💬 + Emoji + Sticker
TEXT_REPLY_ENABLED = _int("TEXT_REPLY_ENABLED", 1)
TEXT_REPLY_CHANCE = _float("TEXT_REPLY_CHANCE", 1.0)
STICKER_REPLY_ENABLED = _int("STICKER_REPLY_ENABLED", 1)
STICKER_REPLY_CHANCE = _float("STICKER_REPLY_CHANCE", 1.0)
AUTO_STICKER_PACK = (os.getenv("AUTO_STICKER_PACK") or "AnimatedEmojies").strip()

# AI combo brain
AI_ENABLED = _int("AI_ENABLED", 1)
AI_REPLY_CHANCE = _float("AI_REPLY_CHANCE", 1.0)
AI_MAX_TIMEOUT = _float("AI_MAX_TIMEOUT", 12)
AI_HISTORY = _int("AI_HISTORY", 6)
WELCOME_ENABLED = _int("WELCOME_ENABLED", 1)
GOODBYE_ENABLED = _int("GOODBYE_ENABLED", 1)

# --- Optional DNS fix ------------------------------------------------------
# Kuch networks (jaise Nepal Telecom) api.telegram.org ka DNS poison/block
# karte hain. Aisa ho to .env me TELEGRAM_API_IP daal dein (real IP), phir
# bot seedha us IP se connect karega. TLS/SNI waise hi rahega (verified).
TELEGRAM_API_IP = (os.getenv("TELEGRAM_API_IP") or "").strip()
if TELEGRAM_API_IP:
    _real_getaddrinfo = socket.getaddrinfo

    def _telegram_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        target = host.decode("ascii", "ignore") if isinstance(host, bytes) else host
        if target and str(target).lower() == "api.telegram.org":
            host = TELEGRAM_API_IP
        return _real_getaddrinfo(host, port, family, type, proto, flags)

    socket.getaddrinfo = _telegram_getaddrinfo
    logger_note = f"DNS override ON: api.telegram.org -> {TELEGRAM_API_IP}"
else:
    logger_note = "DNS override OFF"

# Channel ka target: private channel ho to CHANNEL_ID (numeric) use hoga
if CHANNEL_ID:
    CHANNEL_TARGET: int | str = int(CHANNEL_ID) if CHANNEL_ID.lstrip("-").isdigit() else CHANNEL_ID
else:
    CHANNEL_TARGET = CHANNEL_USERNAME

STORE = Store(DB_PATH)

# ---------------------------------------------------------------------- logs
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "bot.log"

logger = logging.getLogger("reaction-bot")


def setup_logging() -> None:
    level = getattr(logging, (os.getenv("LOG_LEVEL") or "INFO").upper(), logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S"
    )
    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logging.basicConfig(level=level, handlers=[stream, file_handler])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)


# ------------------------------------------------------------------- helpers

def _status(value) -> str:
    """ChatMember status ko plain string me badalta hai (PTB version safe)."""
    return str(getattr(value, "value", value)).lower()


def _is_member(cm) -> bool:
    status = _status(getattr(cm, "status", ""))
    if status == "restricted":
        return bool(getattr(cm, "is_member", False))
    return status in {"member", "administrator", "creator", "owner"}


def is_owner(user_id: int | None) -> bool:
    return bool(OWNER_ID and user_id == OWNER_ID)


def is_group(chat_type: str) -> bool:
    return chat_type in (ChatType.GROUP, ChatType.SUPERGROUP)


async def user_allowed(chat_id: int, user_id: int) -> bool:
    """Verified user / owner / (chat me all-users on) hi reaction paayega."""
    if is_owner(user_id):
        return True
    if STORE.is_verified(user_id):
        return True
    return STORE.all_users_enabled(chat_id)


async def check_channel_member(bot, user_id: int) -> bool | None:
    """True/False return karta hai; None = check hi nahi ho paya."""
    try:
        cm = await bot.get_chat_member(chat_id=CHANNEL_TARGET, user_id=user_id)
    except BadRequest as exc:
        logger.warning("get_chat_member failed: %s", exc)
        return None
    except TelegramError as exc:
        logger.warning("get_chat_member error: %s", exc)
        return None
    return _is_member(cm)


async def is_chat_admin(bot, chat_id: int, user_id: int) -> bool:
    try:
        cm = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    except TelegramError:
        return False
    return _status(cm.status) in {"administrator", "creator", "owner"}


def mention(user) -> str:
    name = (getattr(user, "first_name", None) or getattr(user, "title", None) or "User")
    return f'<a href="tg://user?id={user.id}">{html_lib.escape(name)}</a>'


# ------------------------------------------------------------------ identity
_BOSS_RE = re.compile(
    r"(tera|tumhara|aapka|your)\s+(boss|owner|developer|builder|creator|malik|father|baap)"
    r"|(who\s+(made|built|created)\s+you)"
    r"|(tumhe|tumko|tujhe)\s+kisne",
    re.IGNORECASE,
)
_MADE_RE = re.compile(r"(kisne|kis\s*ne)\s+(banaya|bnaya|build|create)", re.IGNORECASE)
_BOT_REF_RE = re.compile(r"\b(tum|tu|aap|bot|tujhe|tumhe|tumko|you)\b", re.IGNORECASE)
_WHO_RE = re.compile(
    r"(tum|tu|aap)\s+(kon|kaun)\s*(ho|hai|hain)?"
    r"|(who\s+are\s+you)"
    r"|(kaun|kon)\s+ho\s+(tum|aap|tu)"
    r"|(ye|is|this)\s+bot\s+(kon|kaun|who)",
    re.IGNORECASE,
)

IDENTITY_BOSS = "Mujhe Samir Boss Ne Build Kiya he unka tg username : @Samir_Eraxx"
IDENTITY_WHO = (
    "Meh ek program kiya hua Telegram bot hu jo Nepal ka Samir Boss ne build kiya. "
    "Username : @Samir_Eraxx"
)


def identity_reply(text: str) -> str | None:
    """Boss / owner / 'tum kon ho' jaise sawaalon ka pakka jawab."""
    normalized = " ".join((text or "").lower().split())
    if not normalized:
        return None
    if _BOSS_RE.search(normalized):
        return IDENTITY_BOSS
    if _MADE_RE.search(normalized) and _BOT_REF_RE.search(normalized):
        return IDENTITY_BOSS
    if _WHO_RE.search(normalized):
        return IDENTITY_WHO
    return None


# ----------------------------------------------------------------- keyboards
def main_keyboard(bot_username: str, verified: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📢 Channel Join Karein", url=CHANNEL_LINK)],
        [InlineKeyboardButton("✅ Verify", callback_data="verify")],
    ]
    if verified:
        rows.append(
            [
                InlineKeyboardButton(
                    "➕ Group Me Add",
                    url=f"https://t.me/{bot_username}?startgroup=true",
                ),
                InlineKeyboardButton(
                    "➕ Channel Me Add",
                    url=f"https://t.me/{bot_username}?startchannel=true",
                ),
            ]
        )
    else:
        rows.append(
            [InlineKeyboardButton("➕ Group / Channel Me Add (Verify ke baad)", callback_data="addgroup")]
        )
    rows.append([InlineKeyboardButton("📞 Contact", callback_data="contact")])
    return InlineKeyboardMarkup(rows)


def verify_only_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📢 Channel Join Karein", url=CHANNEL_LINK)],
            [InlineKeyboardButton("✅ Verify Karein", callback_data="verify")],
        ]
    )


# --------------------------------------------------------------------- texts
def welcome_text(name: str) -> str:
    name = html_lib.escape(name)
    return (
        f"<b>👋 Namaste {name}!</b>\n\n"
        "Main hoon aapka <b>Auto-Reaction Bot</b> 🤖\n"
        "Group ya channel me jo bhi message aayega, main teen tareeke se react karta hoon:\n"
        "💬 <b>Message reply</b> + 😀 <b>Emoji reaction</b> + 🎭 <b>Sticker</b>\n\n"
        "<b>Kaise use karein:</b>\n"
        "1️⃣ <b>📢 Channel Join</b> button dabayein\n"
        "2️⃣ <b>✅ Verify</b> par click karein\n"
        "3️⃣ <b>➕ Add</b> button se mujhe apne group / channel me add karein\n\n"
        "<b>⚠️ Zaroori:</b> group me reaction ke liye mujhe add karne ke baad "
        "<b>admin</b> banayein (ya BotFather me privacy mode <b>off</b> karein), "
        "tabhi main saare messages dekh paunga.\n\n"
        "<i>Verified hone ke baad aap kisi bhi group/channel me mera vote "
        "(reaction) use kar sakte hain.</i>"
    )


def contact_text() -> str:
    return (
        "📞 <b>Contact / Owner Details</b>\n\n"
        f"<b>Channel Link</b> : {CHANNEL_LINK}\n"
        f"<b>User Name</b> : {OWNER_USERNAME}\n\n"
        "Koi bhi sawaal, help ya custom setup ke liye upar diye channel par "
        "message karein. 🙏"
    )


def verified_text(name: str) -> str:
    name = html_lib.escape(name)
    return (
        f"<b>✅ Verified ho gaya, {name}!</b>\n\n"
        "Ab aap kisi bhi group ya channel me mera vote (reaction) use kar sakte hain.\n"
        "Mujhe apne group/channel me add karne ke liye neeche "
        "<b>➕ Group / Channel Me Add</b> button dabayein.\n\n"
        "<i>Note: group me main sirf verified users ke messages par react karta hoon "
        "(owner sabhi ke messages par).</i>"
    )


# ------------------------------------------------------------------- commands
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not msg:
        return

    STORE.add_user(user.id, user.username, user.first_name)

    if chat and is_group(chat.type):
        bot_username = context.bot.username
        await msg.reply_text(
            "👋 Main yahan group me hoon!\n\n"
            "Reaction ka full setup aur verification ke liye mujhe private me "
            "<b>/start</b> bhejein.",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "🤖 Private Me Start Karein",
                            url=f"https://t.me/{bot_username}?start=group",
                        )
                    ]
                ]
            ),
        )
        return

    verified = STORE.is_verified(user.id) or is_owner(user.id)
    await msg.reply_text(
        welcome_text(user.first_name or "Dost"),
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(context.bot.username, verified),
        disable_web_page_preview=True,
    )


async def cmd_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        contact_text(),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("📢 Channel Join Karein", url=CHANNEL_LINK)]]
        ),
        disable_web_page_preview=True,
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not msg:
        return
    text = (
        "<b>🤖 Help — Auto Reaction Bot</b>\n\n"
        "<b>User commands</b>\n"
        "/start — shuru karein + verify\n"
        "/verify — channel join verify karein\n"
        "/contact — owner / channel details\n"
        "/react 🔥 — kisi message ko reply karke vote lagayein (verified users)\n"
        "/stickers — sticker pool ka count\n"
        "/myid — apni Telegram ID\n"
        "/chatid — is chat ki ID\n\n"
        "<b>Admin commands</b>\n"
        "/sendmode on|off — 💬 Message + Emoji + 🎭 Sticker triple mode\n"
        "/reactall on|off — is group ke sabhi logon ke msg par react\n"
        "/addsticker — kisi sticker ko reply karke pool me add\n"
        "/settings — is chat ki current setting\n\n"
        "<b>Owner commands</b>\n"
        "/stats — bot statistics\n"
        "/broadcast &lt;text&gt; — verified users ko message\n"
        "/loadstickers &lt;pack&gt; — poora sticker pack load (jaise AnimatedEmojies)\n"
        "/clearstickers — sticker pool clear\n\n"
        "<b>Triple mode kya hai?</b>\n"
        "Har message par bot 3 cheezein karta hai:\n"
        "1️⃣ <b>💬 AI smart reply</b> (Groq → Gemini → DeepSeek combo brain)\n"
        "2️⃣ <b>😀 emoji reaction</b> (🔥 ❤️ 😂 🥰 …)\n"
        "3️⃣ <b>🎭 sticker</b> (same mood ka)\n\n"
        "<b>Auto features</b>\n"
        "👋 Naya member aaye → AI welcome\n"
        "🚪 Member leave kare → joke ke saath goodbye\n"
        "➕ Group/channel me add hote hi kaam shuru — <b>/start ki zarurat nahi</b>\n\n"
        "<b>Reaction kaise chunta hoon?</b>\n"
        "Message ka mood dekhta hoon — mazak 🡒 😂🤣, pyaar 🡒 ❤️🥰, "
        "gussa 🡒 😡🤬, dukh 🡒 😢😭, taarif 🡒 👍💯, hype 🡒 🔥⚡.\n"
        "Bina mazak ke message par hansne wala emoji <b>nahi</b> lagta."
    )
    await msg.reply_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)


async def cmd_myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user and update.effective_message:
        await update.effective_message.reply_text(
            f"🆔 Aapki ID: <code>{user.id}</code>", parse_mode=ParseMode.HTML
        )


async def cmd_chatid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat and update.effective_message:
        await update.effective_message.reply_text(
            f"🆔 Is chat ki ID: <code>{chat.id}</code>\nType: {chat.type}",
            parse_mode=ParseMode.HTML,
        )


# ----------------------------------------------------------- verify callbacks
async def cb_verify(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user = query.from_user
    if not user:
        await query.answer()
        return

    await query.answer("Channel membership check kar raha hoon…")

    if is_owner(user.id):
        member: bool | None = True
    else:
        member = await check_channel_member(context.bot, user.id)

    if member is None:
        await query.message.reply_text(
            "⚠️ Verify nahi ho paya (bot ko channel me admin banana padega).\n\n"
            "Aap channel join karke dobara try karein, ya owner se contact karein.",
            reply_markup=verify_only_keyboard(),
        )
        return

    if not member:
        STORE.add_user(user.id, user.username, user.first_name)
        await query.message.reply_text(
            "❌ Aapne abhi tak channel join nahi kiya.\n\n"
            "Pehle <b>📢 Channel Join Karein</b> par click karke channel join karein, "
            "phir <b>✅ Verify</b> dabayein.",
            parse_mode=ParseMode.HTML,
            reply_markup=verify_only_keyboard(),
        )
        return

    STORE.set_verified(user.id, user.username, user.first_name)
    STORE.bump("verifications")
    await query.message.reply_text(
        verified_text(user.first_name or "Dost"),
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(context.bot.username, True),
    )


async def cb_addgroup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user = query.from_user
    if not user:
        await query.answer()
        return

    if not (STORE.is_verified(user.id) or is_owner(user.id)):
        await query.answer("Pehle verify karein!", show_alert=True)
        await query.message.reply_text(
            "🔒 Group me add karne se pehle verify karna zaroori hai.\n\n"
            "Channel join karein, phir <b>✅ Verify</b> dabayein.",
            parse_mode=ParseMode.HTML,
            reply_markup=verify_only_keyboard(),
        )
        return

    await query.answer("Link ready hai 👍")
    group_link = f"https://t.me/{context.bot.username}?startgroup=true"
    channel_link = f"https://t.me/{context.bot.username}?startchannel=true"
    await query.message.reply_text(
        "➕ <b>Mujhe apne group / channel me add karein</b>\n\n"
        f"👥 Group: {group_link}\n"
        f"📢 Channel: {channel_link}\n\n"
        "Add karne ke baad mujhe <b>admin</b> banayein (ya BotFather me privacy mode off "
        "karein), taaki main saare messages par react kar sakoon.",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("➕ Group Me Add", url=group_link),
                    InlineKeyboardButton("➕ Channel Me Add", url=channel_link),
                ]
            ]
        ),
        disable_web_page_preview=True,
    )


async def cb_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    await query.message.reply_text(
        contact_text(),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("📢 Channel Join Karein", url=CHANNEL_LINK)]]
        ),
        disable_web_page_preview=True,
    )


# ------------------------------------------------------------------ reactions
_chat_locks: dict[int, asyncio.Lock] = {}


def chat_lock(chat_id: int) -> asyncio.Lock:
    lock = _chat_locks.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _chat_locks[chat_id] = lock
    return lock


async def send_reactions(bot, chat_id: int, message_id: int, emojis: list[str]) -> bool:
    """Reaction bhejta hai; multi-reaction fail ho to single par fallback."""
    if not emojis:
        return False

    async with chat_lock(chat_id):
        await asyncio.sleep(random.uniform(REACT_DELAY_MIN, REACT_DELAY_MAX))

        attempts = [emojis[:MAX_REACTIONS], emojis[:1]]
        for attempt in attempts:
            if not attempt:
                continue
            try:
                await bot.set_message_reaction(
                    chat_id=chat_id,
                    message_id=message_id,
                    reaction=[ReactionTypeEmoji(emoji) for emoji in attempt],
                    is_big=False,
                )
                STORE.bump("reactions")
                logger.info(
                    "Reacted %s in chat %s (msg %s)", "".join(attempt), chat_id, message_id
                )
                return True
            except RetryAfter as exc:
                wait = float(exc.retry_after) + 1.0
                logger.warning("Flood wait %.1fs in chat %s", wait, chat_id)
                await asyncio.sleep(wait)
            except BadRequest as exc:
                logger.debug("Reaction rejected (%s) chat=%s: %s", "".join(attempt), chat_id, exc)
                continue
            except (Forbidden, TelegramError) as exc:
                logger.warning("Reaction error chat=%s: %s", chat_id, exc)
                return False
    return False


# --------------------------------------------- triple mode (msg + emoji + sticker)
_own_messages: dict[int, deque[int]] = {}
_chat_history: dict[int, deque[str]] = {}
_greeted: dict[tuple[int, int], float] = {}


def remember_message(chat_id: int, author: str, text: str) -> None:
    bucket = _chat_history.get(chat_id)
    if bucket is None:
        bucket = deque(maxlen=max(2, AI_HISTORY))
        _chat_history[chat_id] = bucket
    bucket.append(f"{author}: {text[:150]}")


def history_text(chat_id: int) -> str:
    bucket = _chat_history.get(chat_id)
    return "\n".join(bucket) if bucket else "(khaali)"


def remember_own(chat_id: int, message_id: int) -> None:
    """Bot ke khud bheje messages yaad rakho — warna channel me loop ho jayega."""
    bucket = _own_messages.get(chat_id)
    if bucket is None:
        bucket = deque(maxlen=500)
        _own_messages[chat_id] = bucket
    bucket.append(message_id)


def is_own(chat_id: int, message_id: int) -> bool:
    return message_id in _own_messages.get(chat_id, ())


async def send_trio(
    bot,
    chat,
    msg: Message,
    emojis: list[str],
    text_reply: str,
    ai_factory=None,
) -> None:
    """
    Teen kaam ek message par:
      1) Emoji reaction (turant — kabhi miss nahi)
      2) AI smart text reply 💬 (fail ho to smart template)
      3) Mood-matching sticker
    """
    chat_id = chat.id
    in_channel = chat.type == ChatType.CHANNEL
    reply_to = None if in_channel else msg.message_id

    ai_task = None
    if (
        ai_factory is not None
        and AI_ENABLED
        and AI_REPLY_CHANCE > 0
        and random.random() <= AI_REPLY_CHANCE
        and TEXT_REPLY_ENABLED
    ):
        ai_task = asyncio.create_task(ai_factory())

    # reaction pehle — speed + "react bhool na jaana"
    await send_reactions(bot, chat_id, msg.message_id, emojis)

    if ai_task is not None:
        try:
            ai_text = await asyncio.wait_for(ai_task, timeout=AI_MAX_TIMEOUT)
            if ai_text:
                text_reply = ai_text
        except (asyncio.TimeoutError, asyncio.CancelledError):
            ai_task.cancel()
        except Exception as exc:  # noqa: BLE001
            logger.debug("AI reply unavailable: %s", exc)

    if TEXT_REPLY_ENABLED and random.random() <= TEXT_REPLY_CHANCE:
        try:
            sent = await bot.send_message(
                chat_id=chat_id,
                text=text_reply,
                reply_to_message_id=reply_to,
                allow_sending_without_reply=True,
            )
            remember_own(chat_id, sent.message_id)
            STORE.bump("text_replies")
            logger.info("Text reply in chat %s: %s", chat_id, text_reply)
        except RetryAfter as exc:
            await asyncio.sleep(float(exc.retry_after) + 1.0)
        except TelegramError as exc:
            logger.warning("Text reply failed chat=%s: %s", chat_id, exc)
        await asyncio.sleep(0.3)

    if STICKER_REPLY_ENABLED and random.random() <= STICKER_REPLY_CHANCE:
        file_id = STORE.random_sticker(pick_reaction_emoji_for_sticker(emojis))
        if file_id:
            try:
                sent = await bot.send_sticker(
                    chat_id=chat_id,
                    sticker=file_id,
                    reply_to_message_id=reply_to,
                    allow_sending_without_reply=True,
                )
                remember_own(chat_id, sent.message_id)
                STORE.bump("stickers_sent")
                logger.info("Sticker sent in chat %s", chat_id)
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after) + 1.0)
            except TelegramError as exc:
                logger.warning("Sticker failed chat=%s: %s", chat_id, exc)


def message_kind(message: Message) -> str | None:
    if message.poll:
        return "poll"
    if message.dice:
        return "dice"
    if message.voice:
        return "voice"
    if message.audio:
        return "audio"
    if message.video_note:
        return "video_note"
    if message.animation:
        return "animation"
    if message.video:
        return "video"
    if message.photo:
        return "photo"
    if message.sticker:
        return "sticker"
    if message.document:
        return "document"
    if message.location or message.venue:
        return "location"
    if message.contact:
        return "contact"
    return None


def message_content(msg: Message, kind: str | None, text: str) -> str:
    """AI ko dene ke liye message ka readable content (text na ho to describe)."""
    if text:
        return text
    if kind == "poll" and msg.poll:
        options = " / ".join(o.text for o in (msg.poll.options or [])[:5])
        return f"[poll] {msg.poll.question}" + (f" | options: {options}" if options else "")
    if kind == "dice" and msg.dice:
        return f"[dice 🎲 result: {msg.dice.value}]"
    if kind == "location":
        loc = msg.location or (msg.venue.location if msg.venue else None)
        title = msg.venue.title if msg.venue else ""
        if loc:
            return f"[location] {title} {loc.latitude},{loc.longitude}".strip()
        return "[location bheja]"
    if kind == "contact" and msg.contact:
        return f"[contact] {msg.contact.first_name or ''} {msg.contact.phone_number or ''}".strip()
    return f"[{kind} bheja]" if kind else "[message]"


def voice_media(msg: Message):
    """Voice/audio/video-note ka (file_obj, filename) — STT ke liye."""
    if msg.voice:
        return msg.voice, "voice.ogg"
    if msg.audio:
        return msg.audio, "audio.mp3"
    if msg.video_note:
        return msg.video_note, "video_note.mp4"
    return None


def make_ai_factory(bot, chat, author: str, content: str, media=None):
    """AI reply ka lazy factory — voice ho to pehle transcript, phir reply."""

    async def _factory() -> str | None:
        if media is not None:
            obj, filename = media
            try:
                tg_file = await bot.get_file(obj.file_id)
                raw = bytes(await tg_file.download_as_bytearray())
                if 0 < len(raw) <= 20 * 1024 * 1024:
                    transcript = await brain.transcribe(raw, filename)
                    if transcript:
                        remember_message(chat.id, author, f"[voice] {transcript[:150]}")
                        return await brain.chat_reply(
                            chat.title or str(chat.id),
                            history_text(chat.id),
                            author,
                            f"[voice message] {transcript}",
                        )
            except Exception as exc:  # noqa: BLE001
                logger.debug("Voice transcribe skip: %s", exc)

        return await brain.chat_reply(
            chat.title or str(chat.id), history_text(chat.id), author, content
        )

    return _factory


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Group / supergroup / channel ke har message par: Message + Emoji + Sticker."""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat:
        return
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.CHANNEL):
        return
    if is_own(chat.id, msg.message_id):
        return
    if chat.type != ChatType.CHANNEL and user and user.is_bot:
        return

    # Channel post par user None hota hai — owner ka channel maan lete hain.
    if chat.type == ChatType.CHANNEL:
        allowed = True
    elif user:
        allowed = await user_allowed(chat.id, user.id)
    else:
        allowed = False
    if not allowed:
        return

    text = msg.text or msg.caption or ""
    kind = message_kind(msg)

    # Sticker library auto-build: jo sticker chat me aaye, usse yaad rakho
    if msg.sticker and msg.sticker.file_id:
        STORE.add_sticker(
            msg.sticker.file_id, msg.sticker.emoji, msg.sticker.type, "auto"
        )

    if text:
        emojis = pick_reactions(text, REACTIONS_PER_MESSAGE, MAX_REACTIONS)
        text_reply = pick_reply(text)
    elif kind:
        emojis = pick_media_reactions(kind, REACTIONS_PER_MESSAGE, MAX_REACTIONS)
        text_reply = pick_media_reply(kind)
    else:
        return

    author = (user.first_name if user else None) or chat.title or "Channel"
    content = message_content(msg, kind, text)
    remember_message(chat.id, author, content)

    if not STORE.trio_enabled(chat.id) or not (TEXT_REPLY_ENABLED or STICKER_REPLY_ENABLED):
        await send_reactions(context.bot, chat.id, msg.message_id, emojis)
        return

    identity = identity_reply(text) if text else None
    if identity:
        ai_factory = None
        text_reply = identity
    else:
        media = voice_media(msg) if kind in ("voice", "audio", "video_note") else None
        ai_factory = make_ai_factory(context.bot, chat, author, content, media)

    await send_trio(context.bot, chat, msg, emojis, text_reply, ai_factory)


# -------------------------------------------------------- membership updates
async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Bot ko group/channel me add ya remove kiya gaya."""
    change: ChatMemberUpdated | None = update.my_chat_member
    if not change:
        return

    chat = change.chat
    old_status = _status(change.old_chat_member.status)
    new_status = _status(change.new_chat_member.status)
    was_absent = old_status in {"left", "kicked"}
    is_present = new_status in {"member", "administrator", "creator", "owner"}

    if was_absent and is_present:
        STORE.add_chat(chat.id, chat.title, chat.type)
        # Add hote hi kaam shuru — kisi /start ki zarurat nahi
        STORE.set_all_users(chat.id, chat.title, chat.type, True)
        logger.info("Added to %s (%s) id=%s", chat.title, chat.type, chat.id)

        if is_group(chat.type):
            try:
                await context.bot.send_message(
                    chat.id,
                    "🤖 <b>Samir AI add ho gaya — kaam shuru!</b>\n\n"
                    "Ab is group ke har message par: 💬 AI reply + 😀 emoji reaction "
                    "+ 🎭 sticker. Kisi <code>/start</code> ki zarurat nahi.\n\n"
                    "<b>⚠️ Zaroori:</b> mujhe <b>admin</b> banayein ya BotFather me privacy "
                    "mode <b>off</b> karein — warna main saare messages nahi dekh paunga.\n\n"
                    "Trio band karna ho to <code>/sendmode off</code>. Welcome/Goodbye auto ON hai.",
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError as exc:
                logger.debug("Welcome send failed: %s", exc)

    elif not is_present and not was_absent:
        logger.info("Removed from %s (%s)", chat.title, chat.id)


async def _group_member_change(change: ChatMemberUpdated, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Koi group join kare -> welcome; left ho -> joke ke saath goodbye."""
    if not (WELCOME_ENABLED or GOODBYE_ENABLED):
        return

    chat = change.chat
    member = change.new_chat_member.user or change.old_chat_member.user
    if not member or getattr(member, "is_bot", False):
        return

    was_in = _is_member(change.old_chat_member)
    now_in = _is_member(change.new_chat_member)
    if was_in == now_in:
        return

    key = (chat.id, member.id)
    now = time.time()
    if now - _greeted.get(key, 0.0) < 120:  # duplicate update guard
        return
    if len(_greeted) > 5000:
        _greeted.clear()
    _greeted[key] = now

    name = member.first_name or "Dost"
    title = chat.title or "group"

    try:
        if not was_in and now_in and WELCOME_ENABLED:
            text = await brain.welcome(name, title)
            await context.bot.send_message(chat.id, text)
            logger.info("Welcome sent for %s in %s", name, title)
        elif was_in and not now_in and GOODBYE_ENABLED:
            text = await brain.goodbye(name, title)
            await context.bot.send_message(chat.id, text)
            logger.info("Goodbye sent for %s in %s", name, title)
    except TelegramError as exc:
        logger.warning("Welcome/goodbye failed chat=%s: %s", chat.id, exc)


async def on_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Channel join -> auto verify | Group join/left -> AI welcome/goodbye."""
    change: ChatMemberUpdated | None = update.chat_member
    if not change:
        return

    chat = change.chat

    # ---- group: welcome / goodbye ----
    if is_group(chat.type):
        await _group_member_change(change, context)
        return

    if chat.type != ChatType.CHANNEL:
        return

    is_our_channel = False
    if isinstance(CHANNEL_TARGET, int):
        is_our_channel = chat.id == CHANNEL_TARGET
    else:
        is_our_channel = bool(chat.username) and f"@{chat.username}".lower() == CHANNEL_TARGET.lower()
    if not is_our_channel:
        return

    joined_now = _is_member(change.new_chat_member) and not _is_member(change.old_chat_member)
    if not joined_now:
        return

    member_user = change.new_chat_member.user
    if not STORE.has_user(member_user.id) or STORE.is_verified(member_user.id):
        return

    STORE.set_verified(member_user.id, member_user.username, member_user.first_name)
    STORE.bump("auto_verifications")
    logger.info("Auto-verified user %s after channel join", member_user.id)

    try:
        await context.bot.send_message(
            member_user.id,
            "✅ <b>Auto-verified!</b>\n\n"
            "Aapne channel join kar liya, isliye aap verify ho gaye.\n"
            "Ab kisi bhi group/channel me mera vote (reaction) use kar sakte hain.",
            parse_mode=ParseMode.HTML,
        )
    except TelegramError:
        pass


# --------------------------------------------------------------- admin tools
async def cmd_reactall(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or not is_group(chat.type):
        return

    if not (is_owner(user.id) or await is_chat_admin(context.bot, chat.id, user.id)):
        await msg.reply_text("⛔ Ye command sirf group admin / bot owner ke liye hai.")
        return

    arg = (context.args[0].lower() if context.args else "")
    if arg not in {"on", "off"}:
        await msg.reply_text("Use: /reactall on  ya  /reactall off")
        return

    enabled = arg == "on"
    STORE.set_all_users(chat.id, chat.title, chat.type, enabled)
    await msg.reply_text(
        "✅ Is group ke <b>sabhi users</b> ke messages par reaction ON hai."
        if enabled
        else "✅ Ab sirf <b>verified users</b> ke messages par reaction hoga.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    if not msg or not chat:
        return

    all_users = STORE.all_users_enabled(chat.id)
    trio = STORE.trio_enabled(chat.id)
    await msg.reply_text(
        f"⚙️ <b>Is chat ki setting</b>\n\n"
        f"Chat: <b>{html_lib.escape(chat.title or str(chat.id))}</b>\n"
        f"Triple mode (💬+😀+🎭): <b>{'ON' if trio else 'OFF'}</b>\n"
        f"AI brain: <b>{'ON' if AI_ENABLED else 'OFF'}</b> ({', '.join(brain.provider_names()) or 'template'})\n"
        f"Reaction on all users: <b>{'ON' if all_users else 'OFF'}</b>\n"
        f"Reactions per message: <b>{REACTIONS_PER_MESSAGE}</b> (max {MAX_REACTIONS})\n"
        f"Sticker pool: <b>{STORE.sticker_count()}</b>\n\n"
        f"Badalne ke liye: <code>/sendmode on|off</code>, <code>/reactall on|off</code>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not msg:
        return
    if not is_owner(user.id if user else None):
        return

    text = (
        "📊 <b>Bot Statistics</b>\n\n"
        f"👥 Total users: <b>{STORE.user_count()}</b>\n"
        f"✅ Verified users: <b>{STORE.verified_count()}</b>\n"
        f"💬 Chats: <b>{STORE.chat_count()}</b>\n"
        f"🔥 Reactions sent: <b>{STORE.get_stat('reactions')}</b>\n"
        f"💬 Text replies: <b>{STORE.get_stat('text_replies')}</b>\n"
        f"🎭 Stickers sent: <b>{STORE.get_stat('stickers_sent')}</b>\n"
        f"🎭 Sticker pool: <b>{STORE.sticker_count()}</b>\n"
        f"🧠 AI replies OK/Fail: <b>{brain.stats()['ok']}/{brain.stats()['fail']}</b>\n"
        f"✅ Manual verifications: <b>{STORE.get_stat('verifications')}</b>\n"
        f"⚡ Auto verifications: <b>{STORE.get_stat('auto_verifications')}</b>"
    )
    await msg.reply_text(text, parse_mode=ParseMode.HTML)


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not msg:
        return
    if not is_owner(user.id if user else None):
        return

    if not context.args:
        await msg.reply_text("Use: /broadcast <message>")
        return

    text = " ".join(context.args)
    sent = failed = 0
    for uid in STORE.all_verified():
        try:
            await context.bot.send_message(uid, text)
            sent += 1
        except TelegramError:
            failed += 1
        await asyncio.sleep(0.05)

    await msg.reply_text(f"📣 Broadcast complete.\n✅ Sent: {sent}\n❌ Failed: {failed}")


async def cmd_react(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Verified user kisi bhi message par reply karke /react 🔥 chala sakta hai."""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user:
        return
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.CHANNEL):
        await msg.reply_text("Ye command sirf group / channel me kaam karta hai.")
        return
    if not (is_owner(user.id) or STORE.is_verified(user.id)):
        await msg.reply_text(
            "🔒 Pehle verify karna zaroori hai.\nPrivate me /start bhejein aur "
            "✅ Verify dabayein."
        )
        return

    target = msg.reply_to_message
    if not target:
        await msg.reply_text(
            "Kisi bhi message ko <b>reply</b> karke likhein:\n"
            "<code>/react 🔥</code>  ya  <code>/react ❤️ 😂</code>\n"
            "(bina emoji likhein to main message ka mood dekh kar chun lunga)",
            parse_mode=ParseMode.HTML,
        )
        return

    if context.args:
        emojis = [arg for arg in context.args if arg in ALL_EMOJIS]
        emojis = emojis[:MAX_REACTIONS]
        if not emojis:
            await msg.reply_text(
                "❌ Ye emoji support nahi hai. Example: <code>/react 🔥</code>",
                parse_mode=ParseMode.HTML,
            )
            return
    else:
        text = target.text or target.caption or ""
        emojis = (
            pick_reactions(text, REACTIONS_PER_MESSAGE, MAX_REACTIONS)
            if text
            else ["🔥"]
        )

    ok = await send_reactions(context.bot, chat.id, target.message_id, emojis)
    if not ok:
        await msg.reply_text("❌ Reaction nahi lag paya (permission ya message issue).")


async def cmd_sendmode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Triple mode (Message + Emoji + Sticker) on/off — group admin/owner."""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or not is_group(chat.type):
        return
    if not (is_owner(user.id) or await is_chat_admin(context.bot, chat.id, user.id)):
        await msg.reply_text("⛔ Ye command sirf group admin / bot owner ke liye hai.")
        return

    arg = (context.args[0].lower() if context.args else "")
    if arg not in {"on", "off"}:
        await msg.reply_text(
            "Use: /sendmode on  ya  /sendmode off\n\n"
            "ON  = har message par 💬 text reply + emoji reaction + sticker\n"
            "OFF = sirf emoji reaction",
            parse_mode=ParseMode.HTML,
        )
        return

    enabled = arg == "on"
    STORE.set_trio(chat.id, chat.title, chat.type, enabled)
    await msg.reply_text(
        "✅ <b>Triple mode ON</b> — ab har message par text reply + emoji + sticker aayega."
        if enabled
        else "✅ <b>Triple mode OFF</b> — ab sirf emoji reaction hoga.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_addsticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Kisi sticker ko reply karke /addsticker — bot ke sticker pool me add."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if not (is_owner(user.id) or STORE.is_verified(user.id)):
        await msg.reply_text("🔒 Pehle verify karein (private me /start), phir sticker add ho sakta hai.")
        return

    target = msg.reply_to_message
    if not target or not target.sticker:
        await msg.reply_text("Kisi <b>sticker</b> ko reply karke <code>/addsticker</code> bhejein.")
        return

    sticker = target.sticker
    added = STORE.add_sticker(sticker.file_id, sticker.emoji, sticker.type, f"user:{user.id}")
    await msg.reply_text(
        "✅ Sticker pool me add ho gaya!" if added else "ℹ️ Ye sticker pehle se pool me hai.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_loadstickers(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner: poora public sticker pack load karo — /loadstickers AnimatedEmojies"""
    msg = update.effective_message
    user = update.effective_user
    if not msg:
        return
    if not is_owner(user.id if user else None):
        return

    pack = context.args[0] if context.args else AUTO_STICKER_PACK
    try:
        sticker_set = await context.bot.get_sticker_set(pack)
    except TelegramError as exc:
        await msg.reply_text(f"❌ Pack load nahi hua: {exc}")
        return

    added = 0
    for item in sticker_set.stickers:
        if STORE.add_sticker(item.file_id, item.emoji, item.type, pack):
            added += 1

    await msg.reply_text(
        f"✅ <b>{html_lib.escape(sticker_set.title)}</b> se {added} naye sticker add hue.\n"
        f"Total pool: <b>{STORE.sticker_count()}</b>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_stickers(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if msg:
        await msg.reply_text(f"🎭 Sticker pool me <b>{STORE.sticker_count()}</b> stickers hain.")


async def cmd_clearstickers(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not is_owner(user.id if user else None):
        return

    removed = STORE.clear_stickers()
    await msg.reply_text(f"🧹 {removed} stickers pool se hata diye.")


# ------------------------------------------------------------- error handler
async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Update error: %s", context.error, exc_info=context.error)


# ---------------------------------------------------------------------- main
async def on_startup(application: Application) -> None:
    me = await application.bot.get_me()
    logger.info("✅ Connected as @%s (id=%s) — polling shuru.", me.username, me.id)

    if STICKER_REPLY_ENABLED and AUTO_STICKER_PACK and STORE.sticker_count() == 0:
        try:
            sticker_set = await application.bot.get_sticker_set(AUTO_STICKER_PACK)
            added = 0
            for item in sticker_set.stickers:
                if STORE.add_sticker(item.file_id, item.emoji, item.type, AUTO_STICKER_PACK):
                    added += 1
            logger.info(
                "🎭 Sticker pack '%s' loaded: %s stickers (pool %s)",
                AUTO_STICKER_PACK, added, STORE.sticker_count(),
            )
        except TelegramError as exc:
            logger.warning("Sticker pack load failed (%s): %s", AUTO_STICKER_PACK, exc)

    logger.info(
        "Triple mode -> text:%s (%.0f%%) sticker:%s (%.0f%%)",
        TEXT_REPLY_ENABLED, TEXT_REPLY_CHANCE * 100,
        STICKER_REPLY_ENABLED, STICKER_REPLY_CHANCE * 100,
    )
    providers = brain.provider_names()
    logger.info(
        "🧠 AI brain: %s (reply chance %.0f%%, history %s, STT %s)",
        ", ".join(providers) if providers else "OFF — template replies",
        AI_REPLY_CHANCE * 100,
        AI_HISTORY,
        "on" if brain.groq_key else "off",
    )


def build_app() -> Application:
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(on_startup)
        .connect_timeout(20)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(10)
        .concurrent_updates(True)
        .build()
    )

    # commands
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("contact", cmd_contact))
    app.add_handler(CommandHandler(["verify", "verified"], cb_verify_command))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("chatid", cmd_chatid))
    app.add_handler(CommandHandler("reactall", cmd_reactall))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("broadcast", cmd_broadcast))
    app.add_handler(CommandHandler("react", cmd_react))
    app.add_handler(CommandHandler("sendmode", cmd_sendmode))
    app.add_handler(CommandHandler("addsticker", cmd_addsticker))
    app.add_handler(CommandHandler("loadstickers", cmd_loadstickers))
    app.add_handler(CommandHandler("stickers", cmd_stickers))
    app.add_handler(CommandHandler("clearstickers", cmd_clearstickers))

    # callbacks
    app.add_handler(CallbackQueryHandler(cb_verify, pattern=r"^verify$"))
    app.add_handler(CallbackQueryHandler(cb_addgroup, pattern=r"^addgroup$"))
    app.add_handler(CallbackQueryHandler(cb_contact, pattern=r"^contact$"))

    # membership changes
    app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(ChatMemberHandler(on_chat_member, ChatMemberHandler.CHAT_MEMBER))

    # har group/channel message par reaction (text, voice, poll, file — sab)
    app.add_handler(
        MessageHandler(
            (filters.ChatType.GROUPS | filters.ChatType.CHANNEL)
            & (
                filters.TEXT
                | filters.CAPTION
                | filters.VOICE
                | filters.AUDIO
                | filters.VIDEO
                | filters.VIDEO_NOTE
                | filters.PHOTO
                | filters.Sticker.ALL
                | filters.Document.ALL
                | filters.POLL
                | filters.Dice.ALL
                | filters.LOCATION
                | filters.VENUE
                | filters.CONTACT
                | filters.ANIMATION
            )
            & ~filters.COMMAND,
            on_message,
        )
    )

    app.add_error_handler(on_error)
    return app


async def cb_verify_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """`/verify` bina button ke bhi kaam kare (private ya group me)."""
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not msg:
        return

    if chat and is_group(chat.type):
        # Group me privacy ke liye DM bhejte hain
        try:
            await context.bot.send_message(
                user.id,
                "🔐 Group se verify karne ke liye neeche button dabayein.",
                reply_markup=verify_only_keyboard(),
            )
            await msg.reply_text(
                f"✅ {mention(user)}, aapko private message me verify link bheja gaya hai.",
                parse_mode=ParseMode.HTML,
            )
        except Forbidden:
            await msg.reply_text(
                "⚠️ Pehle mujhe private me /start bhejein, phir verify ho payega."
            )
        return

    member = True if is_owner(user.id) else await check_channel_member(context.bot, user.id)
    if member:
        STORE.set_verified(user.id, user.username, user.first_name)
        STORE.bump("verifications")
        await msg.reply_text(
            verified_text(user.first_name or "Dost"),
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(context.bot.username, True),
        )
    else:
        await msg.reply_text(
            "❌ Aapne channel join nahi kiya (ya check nahi ho paya).\n"
            "Pehle channel join karein, phir verify dabayein.",
            reply_markup=verify_only_keyboard(),
        )


def main() -> None:
    setup_logging()

    if not BOT_TOKEN:
        logger.error(
            "BOT_TOKEN nahi mila. .env file banayein (dekhein .env.example) aur "
            "BOT_TOKEN=... daalein."
        )
        raise SystemExit(1)

    logger.info("Bot start ho raha hai… channel target: %s (%s)", CHANNEL_TARGET, logger_note)
    app = build_app()
    try:
        app.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True,
            bootstrap_retries=5,
        )
    except TelegramError as exc:
        logger.error("❌ Bot start nahi ho paya: %s", exc)
        logger.error("Internet aur api.telegram.org connection check karein.")
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBot band kar diya gaya. 👋")
