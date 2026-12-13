"""
reactions.py — Message ke "mood" ko samajh kar sahi reaction chunne wala engine.

Rules jo follow hote hain:
  * Har category ke apne emoji hain (total pool 30+ reactions).
  * Hansne wala emoji (😂 🤣 😅 😁 😆) SIRF tab lagta hai jab message mein
    sach mein mazak / hasi wali baat ho. Warna kabhi nahi.
  * Ek message par 1 se 3 reactions (config se control hota hai).
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

_SPACE_RE = re.compile(r"\s+")
_LATIN_RE = re.compile(r"^[a-z0-9' ]+$")


@dataclass(frozen=True)
class Category:
    key: str
    emojis: tuple[str, ...]
    words: tuple[str, ...]


# ---------------------------------------------------------------- categories
# Order = priority. Jo category pehle hai, tie hone par wahi jeetegi.

CATEGORIES: tuple[Category, ...] = (
    Category(
        key="funny",
        emojis=("😂", "🤣", "😅", "😁", "😆"),
        words=(
            "haha", "hahaha", "hahah", "hehe", "hihi", "lol", "lolz", "lmao",
            "rofl", "joke", "jokes", "joking", "funny", "comedy", "majak",
            "mazak", "mazedar", "majedaar", "hasi", "hansi", "hasna", "hans",
            "chutkula", "chutkule", "bakchodi", "😂", "🤣", "😅",
            "मजाक", "मज़ाक", "हंसी", "हँसी", "हसी", "चुटकुला", "चुटकुले",
            "मजेदार", "फनी", "कॉमेडी", "हाहा", "लोल",
        ),
    ),
    Category(
        key="congrats",
        emojis=("🎉", "🎊", "🥳", "👏", "🏆"),
        words=(
            "congrats", "congratulation", "congratulations", "badhai", "badhaai",
            "mubarak", "mubarakbad", "shubhkamna", "shubhkamnaye",
            "बधाई", "मुबारक", "शुभकामनाएं", "शुभकामनाएँ", "जीत", "जीत की",
        ),
    ),
    Category(
        key="love",
        emojis=("❤️", "🥰", "😍", "💕", "💘"),
        words=(
            "love", "lovely", "luv", "ily", "pyaar", "pyar", "piyar", "prem",
            "jaan", "jaana", "janu", "dil", "romance", "romantic", "crush",
            "kiss", "miss you", "missu", "cutie", "sweetheart", "babu",
            "प्यार", "प्रेम", "जान", "दिल", "रोमांस", "क्रश", "किस",
        ),
    ),
    Category(
        key="angry",
        emojis=("😡", "🤬", "👎", "😤"),
        words=(
            "angry", "anger", "gussa", "gusse", "krodh", "hate", "nafrat",
            "chid", "chidchida", "bakwas", "bakwaas", "faltu", "worst",
            "😡", "🤬", "👎", "गुस्सा", "गुस्से", "नफरत", "क्रोध", "बकवास",
            "फालतू",
        ),
    ),
    Category(
        key="sad",
        emojis=("😢", "😭", "💔", "🥺"),
        words=(
            "sad", "dukh", "dukhi", "dukh", "crying", "cry", "rona", "ro raha",
            "ro rahi", "heartbroken", "heartbreak", "afsos", "bura laga",
            "tanha", "akela", "😭", "😢", "💔",
            "दुख", "दुःख", "उदास", "रोना", "रो रहा", "रो रही", "दर्द",
            "टूट", "अकेला", "तन्हा",
        ),
    ),
    Category(
        key="wow",
        emojis=("🤯", "😱", "😮", "💥"),
        words=(
            "omg", "wow", "arre", "arey", "are", "shocking", "shock",
            "surprise", "surprised", "hairan", "chauk", "kya baat", "kyaa",
            "🤯", "😱", "😮",
            "अरे", "अरेय", "वाह", "हैरान", "चौंक", "क्या बात",
        ),
    ),
    Category(
        key="thanks",
        emojis=("🙏", "❤️", "🤝", "👍"),
        words=(
            "thank", "thanks", "thanku", "thankyou", "thx", "shukriya",
            "dhanyavad", "dhanyawad", "meharbani", "meherbani",
            "धन्यवाद", "शुक्रिया", "थैंक", "मेहरबानी",
        ),
    ),
    Category(
        key="greet",
        emojis=("👋", "😊", "🫶", "🙂"),
        words=(
            "hi", "hii", "hiii", "hello", "helo", "hey", "namaste",
            "namaskar", "salam", "assalam", "salaam", "good morning", "gm",
            "good night", "gn", "good evening", "good afternoon",
            "नमस्ते", "नमस्कार", "हैलो", "हाय", "सलाम", "गुड मॉर्निंग",
        ),
    ),
    Category(
        key="hype",
        emojis=("🔥", "⚡", "🚀", "💥", "🎯"),
        words=(
            "fire", "op", "banger", "goat", "blast", "dhamaka", "hype",
            "zabardast", "zaberdast", "shandar", "shaandar", "dhasu", "faad",
            "fadu", "killer", "🔥", "⚡",
            "धमाका", "जबरदस्त", "शानदार", "फाड़", "फ़ायर", "गोट",
        ),
    ),
    Category(
        key="praise",
        emojis=("👍", "👏", "🙌", "💯", "⭐", "🏅"),
        words=(
            "good", "great", "nice", "awesome", "amazing", "excellent",
            "perfect", "best", "mast", "mst", "badhiya", "badiya", "badhiyaa",
            "sahi", "shai", "achi", "achha", "acha", "behtarin", "behtareen",
            "शानदार", "अच्छा", "अच्छी", "बढ़िया", "सही", "बेहतरीन", "महान",
            "बेस्ट",
        ),
    ),
    Category(
        key="think",
        emojis=("🤔", "👀", "🧐", "🤨"),
        words=(
            "why", "what", "how", "when", "who", "where", "which",
            "kya", "kyu", "kyun", "kaise", "kab", "kaun", "kahan", "kaha",
            "sach", "really", "seriously", "hmm", "hmmm",
            "क्या", "क्यों", "कैसे", "कब", "कौन", "कहाँ", "कहां", "सच",
            "हम्म",
        ),
    ),
)

# Neutral / fallback pool — yahan hansne wala emoji kabhi nahi aata.
NEUTRAL_EMOJIS: tuple[str, ...] = ("👍", "🔥", "❤️", "👏", "💯")

# Bot jo bhi emoji use kar sakta hai (manual /react ke liye validation)
ALL_EMOJIS: frozenset[str] = frozenset(
    [emoji for cat in CATEGORIES for emoji in cat.emojis] + list(NEUTRAL_EMOJIS)
)

# Media (voice / video / photo etc.) ke liye
MEDIA_EMOJIS: dict[str, tuple[str, ...]] = {
    "voice": ("🎧", "🔥", "❤️", "👍", "👏"),
    "audio": ("🎧", "🔥", "❤️", "👍", "🎶"),
    "video": ("🔥", "🎬", "👀", "👏", "👍"),
    "video_note": ("🔥", "😮", "👏", "👍"),
    "photo": ("🔥", "❤️", "👍", "😍", "👏"),
    "sticker": ("👍", "🔥", "❤️"),
    "document": ("👍", "🔥", "👏"),
    "poll": ("🤔", "👀", "🔥", "👍", "💯"),
    "dice": ("🔥", "😮", "👍", "🎲"),
    "location": ("🔥", "👍", "👀", "📍"),
    "contact": ("👍", "🔥", "👏", "🙏"),
    "animation": ("🔥", "😮", "😂", "👏"),
    "gif": ("😂", "🔥", "😮", "👏"),
}

# Text reply jo bot message ke saath bhejta hai (mood ke hisaab se)
REPLIES: dict[str, tuple[str, ...]] = {
    "funny": ("😂😂😂 bhai ye toh mast tha!", "🤣🤣 ekdum badhiya joke!", "Haha 😂😂 maza aa gaya!"),
    "congrats": ("🎉🎉 badhai ho bhai!", "🥳🥳 congratulations!", "🏆🏆 kamaal kar diya!"),
    "love": ("❤️❤️ dil khush kar diya!", "🥰🥰 so sweet!", "💕💕 mast hai yaar!"),
    "angry": ("😤😤 chill bhai!", "🤬🤬 kya hua bhai?", "😡😡 shaant ho jao yaar!"),
    "sad": ("😢😢 kya hua bhai? sab theek?", "💔 take care yaar.", "🥺🥺 himmat rakho!"),
    "wow": ("🤯🤯 kya baat!", "😱😱 sach me?!", "😮😮 ye toh naya hai!"),
    "thanks": ("🙏🙏 arre koi baat nahi!", "🤝🤝 always bhai!", "❤️❤️ welcome!"),
    "greet": ("👋👋 hello bhai!", "😊😊 namaste!", "🫶🫶 kaise ho?"),
    "hype": ("🔥🔥🔥 zabardast!", "🚀🚀 op bhai!", "💥💥 dhamaka!"),
    "praise": ("👏👏 badhiya!", "💯💯 sahi hai bhai!", "🙌🙌 mast!"),
    "think": ("🤔🤔 hmm...", "👀👀 dekhte hain!", "🧐🧐 interesting!"),
    "neutral": ("👍👍 mast!", "🔥🔥 nice!", "❤️❤️ badhiya!"),
}

MEDIA_REPLIES: dict[str, tuple[str, ...]] = {
    "voice": ("🎧🎧 mast awaaz!", "🔥🔥 badhiya voice!", "👏👏 kya baat!"),
    "audio": ("🎧🎧 mast track!", "🔥🔥 full volume!", "👏👏 nice!"),
    "video": ("🎬🎬 mast video!", "🔥🔥🔥 kya baat!", "👏👏 badhiya!"),
    "video_note": ("🔥🔥 mast!", "😮😮 badhiya!", "👏👏 kya baat!"),
    "photo": ("📸📸 mast photo!", "❤️❤️ nice!", "🔥🔥 badhiya!"),
    "sticker": ("😄😄 mast sticker!", "😂😂 ekdum sahi!", "👍👍 badhiya!"),
    "document": ("👍👍 nice!", "🔥🔥 mast!", "👏👏 badhiya!"),
    "poll": ("🗳️🗳️ mast poll!", "🤔🤔 sochne wali baat!", "👀👀 dekhte hain result!"),
    "dice": ("🎲🎲 kya roll!", "🔥🔥 mast!", "😮😮 kya baat!"),
    "location": ("📍📍 mast jagah!", "👀👀 dekhte hain!", "🔥🔥 badhiya!"),
    "contact": ("👍👍 contact mil gaya!", "👏👏 badhiya!", "🔥🔥 nice!"),
    "animation": ("😂😂 mast GIF!", "🔥🔥 badhiya!", "👏👏 kya baat!"),
    "gif": ("😂😂 mast GIF!", "🔥🔥 badhiya!", "👏👏 kya baat!"),
}


def _prepare(text: str) -> str:
    return _SPACE_RE.sub(" ", text.lower()).strip()


def _hit(text: str, word: str) -> bool:
    """Latin words ke liye word-boundary match, baaki (Hindi/emoji) ke liye substring."""
    if _LATIN_RE.match(word):
        return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text) is not None
    return word in text


def analyse(text: str) -> list[tuple[Category, int]]:
    """Text ko score karke categories return karta hai (best pehle)."""
    prepared = _prepare(text or "")
    if not prepared:
        return []

    scored: list[tuple[int, int, Category]] = []
    for index, cat in enumerate(CATEGORIES):
        hits = sum(1 for word in cat.words if _hit(prepared, word))
        if hits:
            scored.append((hits, -index, cat))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [(cat, hits) for hits, _, cat in scored]


def _fill_unique(candidates: tuple[str, ...], count: int, used: set[str]) -> list[str]:
    pool = [e for e in candidates if e not in used]
    if not pool:
        return []
    take = min(count, len(pool))
    picked = random.sample(pool, take)
    used.update(picked)
    return picked


def pick_reactions(text: str, count: int = 2, max_count: int = 3) -> list[str]:
    """Message ke hisaab se reaction emojis chunta hai."""
    count = max(1, min(count, max_count))
    ranked = analyse(text)

    if not ranked:
        return _fill_unique(NEUTRAL_EMOJIS, count, set())

    used: set[str] = set()
    primary, primary_hits = ranked[0]
    picked = _fill_unique(primary.emojis, count, used)

    # Agar message mein ek se zyada strong category hai (jaise "love you bhai fire"),
    # to ek supporting reaction bhi mila dete hain — lekin count se zyada nahi.
    if len(picked) < count and len(ranked) > 1:
        secondary, secondary_hits = ranked[1]
        if secondary_hits >= 1:
            extra = _fill_unique(secondary.emojis, count - len(picked), used)
            picked.extend(extra)

    if len(picked) < count:
        picked.extend(_fill_unique(NEUTRAL_EMOJIS, count - len(picked), used))

    # Safety: hansne wale emoji sirf "funny" category ke saath allowed.
    if primary.key != "funny":
        laughing = {"😂", "🤣", "😅", "😁", "😆"}
        picked = [e for e in picked if e not in laughing] or ["👍"]

    return picked[:count]


def pick_media_reactions(kind: str, count: int = 2, max_count: int = 3) -> list[str]:
    """Voice / video / photo etc. ke liye reactions."""
    count = max(1, min(count, max_count))
    pool = MEDIA_EMOJIS.get(kind, NEUTRAL_EMOJIS)
    return _fill_unique(pool, count, set())


def pick_reply(text: str) -> str:
    """Message ke mood ke hisaab se chhota text reply."""
    ranked = analyse(text)
    key = ranked[0][0].key if ranked else "neutral"
    return random.choice(REPLIES.get(key, REPLIES["neutral"]))


def pick_media_reply(kind: str) -> str:
    """Voice / video / photo etc. par chhota text reply."""
    return random.choice(MEDIA_REPLIES.get(kind, REPLIES["neutral"]))


def pick_reaction_emoji_for_sticker(emojis: list[str]) -> list[str]:
    """Sticker match karne ke liye emoji variants (❤️ aur ❤ same maane jayein)."""
    variants: list[str] = []
    for emoji in emojis:
        variants.append(emoji)
        base = emoji.replace("\ufe0f", "")
        if base != emoji:
            variants.append(base)
        else:
            variants.append(emoji + "\ufe0f")
    return variants


def describe(text: str) -> str:
    """Debug/help ke liye: kaunsi category detect hui."""
    ranked = analyse(text)
    if not ranked:
        return "neutral"
    return ranked[0][0].key


if __name__ == "__main__":  # chhota manual test
    samples = [
        "bhai bahut funny joke tha 😂😂",
        "I love you jaan ❤️",
        "yaar bahut bura laga, ro raha hoon",
        "kya hai ye? kaise hua?",
        "zabardast performance 🔥",
        "good morning doston",
        "thank you bhai",
        "aaj khana bahut tasty tha",
        "hello kaise ho",
    ]
    for s in samples:
        print(f"{describe(s):10s} | {pick_reactions(s)!r:45s} | {s}")
