"""
ai.py — "Combo Brain" 🧠
=======================

Ek hi `brain` object, teen AI providers ke saath failover:

    Groq (fast)  ->  Gemini  ->  DeepSeek

- Pehla provider fail ho to agla try hota hai.
- Dead provider (invalid key / no balance / timeout) 5-10 min ke liye skip.
- Global rate-limit taaki free-tier quota na udde.
- Kuch bhi kaam na kare to `None` return karta hai; bot tab apna
  smart template reply use karta hai (isliye reply kabhi miss nahi hota).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

# .env ko yahin load karo — AIBrain import hote hi keys ready honi chahiye.
load_dotenv(Path(__file__).resolve().parent / ".env")

log = logging.getLogger("ai")

# --------------------------------------------------------------------- prompt
SYSTEM_PROMPT = (
    "Tum 'Samir AI' ho — Nepal ke Samir Boss ka banaya hua witty, smart Telegram bot. "
    "Rules:\n"
    "- 🔴 SABSE ZAROORI: user jis bhasha aur script me likhe, usi me jawab do. "
    "Hindi (Devanagari) → Hindi, Urdu (اردو) → Urdu, Nepali → Nepali, Bengali → Bengali, "
    "English → English, Hinglish (Roman Hindi) → Hinglish, Arabic → Arabic, Tamil → Tamil, "
    "aur duniya ki koi bhi bhasha → wahi bhasha.\n"
    "- Chhota jawab: 1-2 line, max 18 shabd, dostana aur thoda witty.\n"
    "- User mazak kare to halka humour/roast, warna normal smart reply.\n"
    "- Gaali, abuse, adult, political ya religious controversy bilkul nahi.\n"
    "- Sirf reply text do — koi 'Reply:', quote ya prefix nahi. 1-2 emoji allowed.\n"
    "- Tum ek Telegram bot ho jo Samir Boss ne build kiya — is baat ko chhupana nahi.\n"
    "- Agar koi tumhare boss / owner / developer / builder / creator / father ke baare me puche, "
    "to sirf yeh bolo: 'Mujhe Samir Boss Ne Build Kiya he unka tg username : @Samir_Eraxx'. "
    "Kisi aur ka naam kabhi mat lena.\n"
    "- Agar koi puche tum kaun ho, to bolo: 'Meh ek program kiya hua Telegram bot hu jo Nepal ka "
    "Samir Boss ne build kiya. Username : @Samir_Eraxx'."
)

WELCOME_PROMPT = (
    "Group '{title}' me naya member '{name}' aaya hai. "
    "Ek warm + funny Hinglish welcome line likho, maximum 14 shabd, 1-2 emoji ke saath. "
    "Sirf welcome line do, koi prefix nahi."
)

GOODBYE_PROMPT = (
    "'{name}' group '{title}' se chhod ke chala gaya. "
    "Ek halka funny Hinglish goodbye line likho (joke style), maximum 14 shabd, 1-2 emoji. "
    "Sirf line do, koi prefix nahi."
)

# Fallbacks (AI fail ho to ye use honge)
WELCOME_FALLBACKS = (
    "👋 Welcome {name}! Yahan aake tumhara din ban gaya 😄",
    "🎉 {name} aa gaya! Ab group me double masti hogi 😎",
    "🚀 Welcome {name}! Chai leke aao, baitho 😁",
    "✨ {name} ji, swagat hai! Ab shuru karo masti 🔥",
)
GOODBYE_FALLBACKS = (
    "👋 {name} chala gaya… ab group thoda suna suna lagega 😅",
    "😂 {name} bina bye bole bhaag gaya! Jaldi wapas aana.",
    "🚪 {name} ne exit maar di… drama queen 😜",
    "😢 {name} gaya, par uski yaadein rahengi… ya na rahein 😂",
)


def _clean(text: str) -> str:
    text = (text or "").strip()
    for prefix in ("Reply:", "reply:", "Samir AI:", "Bot:"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    text = text.strip().strip('"').strip("'").strip()
    text = " ".join(text.split())
    if len(text) > 240:
        text = text[:237].rstrip() + "…"
    return text


# ------------------------------------------------------- language detection
# Script ranges — user ki script detect karke usi script me jawab force karte hain.
_SCRIPT_RANGES: tuple[tuple[str, tuple[tuple[int, int], ...]], ...] = (
    ("Hindi/Nepali (Devanagari)", ((0x0900, 0x097F),)),
    ("Bengali", ((0x0980, 0x09FF),)),
    ("Urdu", ((0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF))),
    ("Punjabi (Gurmukhi)", ((0x0A00, 0x0A7F),)),
    ("Gujarati", ((0x0A80, 0x0AFF),)),
    ("Tamil", ((0x0B80, 0x0BFF),)),
    ("Telugu", ((0x0C00, 0x0C7F),)),
    ("Kannada", ((0x0C80, 0x0CFF),)),
    ("Malayalam", ((0x0D00, 0x0D7F),)),
    ("Thai", ((0x0E00, 0x0E7F),)),
    ("Chinese", ((0x4E00, 0x9FFF),)),
    ("Japanese", ((0x3040, 0x30FF),)),
    ("Korean", ((0xAC00, 0xD7AF),)),
    ("Russian (Cyrillic)", ((0x0400, 0x04FF),)),
)


def detect_language(text: str) -> tuple[str, tuple[tuple[int, int], ...]] | None:
    """Text ki script detect karta hai: (naam, ranges) ya None (Latin/unknown)."""
    if not text:
        return None
    counts: dict[str, int] = {}
    for name, ranges in _SCRIPT_RANGES:
        hits = sum(
            1 for ch in text if any(lo <= ord(ch) <= hi for lo, hi in ranges)
        )
        if hits:
            counts[name] = hits
    if not counts:
        return None
    name = max(counts, key=counts.get)
    ranges = next(r for n, r in _SCRIPT_RANGES if n == name)
    return name, ranges


def _has_script(text: str, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(any(lo <= ord(ch) <= hi for lo, hi in ranges) for ch in text)


class _Provider:
    def __init__(self, name, url, headers, body, parser, timeout):
        self.name = name
        self.url = url
        self.headers = headers
        self.body = body
        self.parser = parser
        self.timeout = timeout


def _openai_parser(data):
    return data["choices"][0]["message"]["content"]


def _gemini_parser(data):
    return data["candidates"][0]["content"]["parts"][0]["text"]


class AIBrain:
    def __init__(self) -> None:
        self.enabled = (os.getenv("AI_ENABLED", "1") or "1").strip() not in ("0", "false", "False", "")
        self.order = [
            p.strip().lower()
            for p in (os.getenv("AI_PROVIDER_ORDER") or "groq,gemini,deepseek").split(",")
            if p.strip()
        ]
        self.groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
        self.deepseek_key = (os.getenv("DEEPSEEK_API_KEY") or "").strip()
        self.gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()

        self.groq_model = (os.getenv("AI_GROQ_MODEL") or "qwen/qwen3.8-27b").strip()
        self.deepseek_model = (os.getenv("AI_DEEPSEEK_MODEL") or "deepseek-chat").strip()
        self.gemini_model = (os.getenv("AI_GEMINI_MODEL") or "gemini-3.8-flash").strip()

        self.stt_model = (os.getenv("AI_STT_MODEL") or "whisper-large-v3-turbo").strip()

        self.max_timeout = float(os.getenv("AI_MAX_TIMEOUT") or 12)
        self.rpm = int(os.getenv("AI_RPM_LIMIT") or 20)
        self.temperature = float(os.getenv("AI_TEMPERATURE") or 0.85)
        self.max_tokens = int(os.getenv("AI_MAX_TOKENS") or 90)

        self._cooldown: dict[str, float] = {}
        self._window: list[float] = []
        self._rate_lock = asyncio.Lock()
        self._stats = {"ok": 0, "fail": 0, "skipped": 0}

    # ------------------------------------------------------------ providers
    def _providers(self) -> list[_Provider]:
        out: list[_Provider] = []

        for name in self.order:
            if name == "groq" and self.groq_key:
                out.append(
                    _Provider(
                        "groq",
                        "https://api.groq.com/openai/v1/chat/completions",
                        {"Authorization": f"Bearer {self.groq_key}", "Content-Type": "application/json"},
                        {"model": self.groq_model, "max_tokens": self.max_tokens,
                         "temperature": self.temperature},
                        _openai_parser,
                        7.0,
                    )
                )
            elif name == "deepseek" and self.deepseek_key:
                out.append(
                    _Provider(
                        "deepseek",
                        "https://api.deepseek.com/chat/completions",
                        {"Authorization": f"Bearer {self.deepseek_key}", "Content-Type": "application/json"},
                        {"model": self.deepseek_model, "max_tokens": self.max_tokens,
                         "temperature": self.temperature},
                        _openai_parser,
                        10.0,
                    )
                )
            elif name == "gemini" and self.gemini_key:
                out.append(
                    _Provider(
                        "gemini",
                        f"https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{self.gemini_model}:generateContent?key={self.gemini_key}",
                        {"Content-Type": "application/json"},
                        {"generationConfig": {"temperature": self.temperature,
                                              "maxOutputTokens": self.max_tokens}},
                        _gemini_parser,
                        10.0,
                    )
                )
        return out

    async def _rate_ok(self) -> bool:
        async with self._rate_lock:
            now = time.time()
            self._window = [t for t in self._window if now - t < 60]
            if len(self._window) >= self.rpm:
                self._stats["skipped"] += 1
                return False
            self._window.append(now)
            return True

    # ---------------------------------------------------------------- core
    async def complete(self, system: str, user_prompt: str) -> str | None:
        if not self.enabled:
            return None
        if not await self._rate_ok():
            return None

        for provider in self._providers():
            if time.time() < self._cooldown.get(provider.name, 0):
                continue

            if provider.name == "gemini":
                payload = dict(provider.body)
                payload["contents"] = [
                    {"role": "user", "parts": [{"text": f"{system}\n\n{user_prompt}"}]}
                ]
            else:
                payload = dict(provider.body)
                payload["messages"] = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_prompt},
                ]

            try:
                timeout = min(provider.timeout, self.max_timeout)
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(provider.url, headers=provider.headers, json=payload)
                if resp.status_code != 200:
                    self._cool(provider.name, resp.text, hard=resp.status_code in (401, 402, 403, 429))
                    continue
                data = resp.json()
                text = _clean(provider.parser(data))
                if not text:
                    self._cool(provider.name, "empty response", hard=False)
                    continue
                self._stats["ok"] += 1
                log.info("AI reply via %s (%s chars)", provider.name, len(text))
                return text
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                self._cool(provider.name, f"{type(exc).__name__}: {exc}", hard=False)
            except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
                self._cool(provider.name, f"parse: {exc}", hard=False)
            except Exception as exc:  # noqa: BLE001
                self._cool(provider.name, f"{type(exc).__name__}: {exc}", hard=False)

        self._stats["fail"] += 1
        return None

    def _cool(self, provider: str, reason: str, hard: bool) -> None:
        seconds = 600 if hard else 90
        self._cooldown[provider] = time.time() + seconds
        log.warning("AI provider %s skip %ss (%s)", provider, seconds, str(reason)[:180])

    # ------------------------------------------------------------- voice (STT)
    async def transcribe(self, audio: bytes, filename: str = "voice.ogg") -> str | None:
        """Voice / audio ko text me badalta hai (Groq Whisper). Fail ho to None."""
        if not self.groq_key or not audio:
            return None
        if time.time() < self._cooldown.get("groq-stt", 0):
            return None
        try:
            files = {"file": (filename, audio, "application/octet-stream")}
            data = {"model": self.stt_model, "response_format": "json"}
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self.groq_key}"},
                    data=data,
                    files=files,
                )
            if resp.status_code != 200:
                self._cooldown["groq-stt"] = time.time() + 300
                log.warning("STT fail %s: %s", resp.status_code, resp.text[:160])
                return None
            text = (resp.json().get("text") or "").strip()
            if not text:
                return None
            log.info("Voice transcript (%s chars): %s", len(text), text[:100])
            return text[:500]
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            self._cooldown["groq-stt"] = time.time() + 60
            log.warning("STT network error: %s", exc)
        except Exception as exc:  # noqa: BLE001
            log.warning("STT error: %s", exc)
        return None

    # ----------------------------------------------------------- shortcuts
    async def chat_reply(self, chat_title: str, history: str, author: str, message: str) -> str | None:
        lang = detect_language(message)
        lang_hint = ""
        if lang:
            lang_hint = (
                f"\nBhasha rule: user ne '{lang[0]}' script me likha hai. "
                f"Jawab SIRF {lang[0]} me do — Roman/English me bilkul nahi.\n"
            )

        prompt = (
            f"Chat: {chat_title}\n"
            f"Recent messages:\n{history}\n"
            f"New message from {author}: {message}\n"
            "Ab ek short reply do — usi bhasha/script me jis me new message likha hai:"
            f"{lang_hint}"
        )
        text = await self.complete(SYSTEM_PROMPT, prompt)

        # Script check: agar user Devanagari/Bengali/Urdu me likha par reply Roman me
        # aaya, to ek strict retry.
        if text and lang and not _has_script(text, lang[1]):
            strict = prompt + (
                f"STRICT: pichla jawab galat bhasha me tha. Ab SIRF {lang[0]} "
                "script me likho, Roman letters me nahi."
            )
            retry = await self.complete(SYSTEM_PROMPT, strict)
            if retry and _has_script(retry, lang[1]):
                text = retry
        return text

    async def welcome(self, name: str, title: str) -> str:
        text = await self.complete(
            SYSTEM_PROMPT,
            WELCOME_PROMPT.format(name=name, title=title),
        )
        if text:
            return text
        return random.choice(WELCOME_FALLBACKS).format(name=name)

    async def goodbye(self, name: str, title: str) -> str:
        text = await self.complete(
            SYSTEM_PROMPT,
            GOODBYE_PROMPT.format(name=name, title=title),
        )
        if text:
            return text
        return random.choice(GOODBYE_FALLBACKS).format(name=name)

    def stats(self) -> dict:
        return dict(self._stats)

    def provider_names(self) -> list[str]:
        return [p.name for p in self._providers()]


# Singleton — bot.py isi ko import karta hai
brain = AIBrain()
