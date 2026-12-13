# 🤖 Telegram Auto-Reaction Bot

> 📁 **Project folder:** `/sdcard/Samir_2027Tg` — yahi main folder hai, future updates
> seedha isi folder ki files me hote hain.

Ek terminal se chalne wala Telegram bot jo:

- 📢 Group **aur** channel ke messages par **message ke mood ke hisaab se** reaction deta hai
  (🔥 ❤️ 🥰 😂 🤯 👍 💯 … — **30+ reaction ka pool**).
- 💬 **Triple Mode:** har message par teeno — **Message reply + Emoji reaction + Sticker**
  (voice/video/photo/sticker sab par).
- 🧠 **AI Combo Brain:** smart replies — **Groq → Gemini → DeepSeek**
  failover ke saath (ek fail ho to agla, sab fail ho to smart template).
- 🌏 **Auto language:** user jis bhasha me likhe (Hindi, Urdu, Nepali, Bengali, English,
  Hinglish… duniya ki koi bhi bhasha) — bot **usi bhasha me** reply karta hai.
- 🗣️ **Voice padh kar reply:** voice / audio / video-note ko **Groq Whisper** se text me
  badal kar usi baat ka jawab deta hai (fail ho to smart template).
- 🗳️ **Poll, dice, location, contact, file** — sab par emoji reaction + reply + sticker.
- 🕵️ **Boss/owner sawaal:** "tum kon ho / kisne banaya / tera boss kaun" par pakka jawab —
  *Mujhe Samir Boss Ne Build Kiya he unka tg username : @Samir_Eraxx*.
- 👋 **Naya member** aaye → AI welcome · 🚪 **Member leave** kare → joke ke saath goodbye.
- ⚡ Group / channel me **add hote hi kaam shuru** — kisi `/start` ki zarurat nahi.
- 📵 **Inbox (DM) me bot kisi ko reply nahi karta** — sirf groups/channels me kaam.
- 😂 **Hansne wala emoji sirf tab** lagata hai jab message mein sach mein mazak / hasi wali baat ho.
  Bina baat kisi ki message par hasi nahi.
- 🔐 **Channel-join verification** gate: pehle channel join → **Verify** → phir hi bot ka
  "vote" (reaction) kisi bhi group/channel mein use ho sakta hai.
- 📞 Start par **Channel Link** + **User Name** + **Contact** button.

```
Channel Link : https://t.me/myra_ai16
User Name    : Samir_Eraxx
```

---

## 📁 Project structure

| File | Kaam |
|---|---|
| `bot.py` | Main bot (commands, verification, reactions, admin tools) |
| `ai.py` | Combo AI brain (Groq → Gemini → DeepSeek) + voice STT |
| `reactions.py` | Message padh kar sahi emoji chunne wala engine |
| `storage.py` | SQLite database (users, chats, stats) |
| `health.py` | Cloud (Render/Railway) ke liye chhota health server |
| `start.sh` | Cloud launcher (health server + bot) |
| `Dockerfile` | Cloud deployment image |
| `render.yaml` | Render par ek-click deploy blueprint |
| `HOSTING.md` | **24/7 cloud hosting ki step-by-step guide** |
| `requirements.txt` | Python dependencies |
| `.env.example` | Config ka sample — isko `.env` banayein |
| `run.sh` | Bot chalane ka script |
| `data/bot.db` | Database (pehli baar chalne par banega) |
| `logs/bot.log` | Bot ke logs |

---

## 🚀 Setup (5 minute)

### 1) Bot banayein — @BotFather

1. Telegram mein **@BotFather** kholein → `/newbot`
2. Naam aur username dein → **token** copy karein.
3. **Privacy mode OFF karein** (bahut zaroori, warna bot group ke saare messages nahi dekh
   paayega):
   - `/setprivacy` → apna bot chunein → **Disable**
4. (Optional) Bot ka description/photo set karein: `/setdescription`, `/setuserpic`

### 2) Channel me bot ko admin banayein

Verification ke liye bot ko channel ka membership check karna hota hai, isliye:

- Apna channel **Myra AI** (`@myra_ai16`) kholein
- **Administrators → Add Admin → apna bot search karein → add** (kam se kam
  "Manage Members" / sab default permission)

> Private channel hai to channel ki numeric ID `-100...` `.env` me `CHANNEL_ID` me daalein.

### 3) Config bharein

```bash
cd /sdcard/Samir_2027Tg
cp .env.example .env
nano .env      # BOT_TOKEN aur OWNER_ID zaroor daalein
```

Apni Telegram ID pata karne ke liye bot ko start karke `/myid` bhejein, ya
[@userinfobot](https://t.me/userinfobot) se lein.

Zaroori lines:

```env
BOT_TOKEN=123456:AA...
OWNER_ID=123456789
CHANNEL_USERNAME=@myra_ai16
CHANNEL_LINK=https://t.me/myra_ai16
OWNER_USERNAME=Samir_Eraxx
REACTIONS_PER_MESSAGE=2
MAX_REACTIONS=3

# Triple mode: Message 💬 + Emoji + Sticker
TEXT_REPLY_ENABLED=1
TEXT_REPLY_CHANCE=1.0
STICKER_REPLY_ENABLED=1
STICKER_REPLY_CHANCE=1.0
AUTO_STICKER_PACK=AnimatedEmojies

# AI combo brain (Groq -> Gemini -> DeepSeek)
AI_ENABLED=1
AI_PROVIDER_ORDER=groq,gemini,deepseek
GROQ_API_KEY=gsk_...
AI_GROQ_MODEL=qwen/qwen3.8-27b
GEMINI_API_KEY=AQ....
AI_GEMINI_MODEL=gemini-3.8-flash
DEEPSEEK_API_KEY=sk-...
AI_DEEPSEEK_MODEL=deepseek-chat
AI_REPLY_CHANCE=1.0
AI_MAX_TIMEOUT=12
AI_RPM_LIMIT=20
AI_HISTORY=6
# Voice -> text (Groq Whisper)
AI_STT_MODEL=whisper-large-v3-turbo

# Auto welcome / goodbye
WELCOME_ENABLED=1
GOODBYE_ENABLED=1
```

### 4) Dependencies + run

```bash
cd /sdcard/Samir_2027Tg
python3 -m pip install -r requirements.txt
./run.sh
```

`run.sh` khud aisa Python dhoondh leta hai jisme dependency installed ho. Agar
`python3 -m pip` na chale to jo Python aap use karte hain usse install karein, jaise:

```bash
python3.14 -m pip install -r requirements.txt
python3.14 bot.py
```

### 5) 24/7 chalane ke liye (optional)

**Phone/data ke bina 24/7 chalana hai?** → [`HOSTING.md`](HOSTING.md) follow karo
(Render free + UptimeRobot ping). Cloud par ek baar deploy hone ke baad aapka
phone band ho to bhi bot chalta rahega.

Phone par hi chalana ho to:

```bash
# tmux ke andar
tmux new -s reactbot
./run.sh
# Ctrl+B phir D  → detach
```

Ya background me:

```bash
nohup ./run.sh > bot.out 2>&1 &
```

---

## 🧑‍💻 User flow

1. User bot ko **/start** karta hai.
2. Usse dikhta hai:
   - 📢 **Channel Join Karein**
   - ✅ **Verify**
   - ➕ **Group / Channel Me Add** (verify se pehle click kare to verify ka prompt aata hai)
   - 📞 **Contact**
3. **Join** → **Verify** dabata hai. Bot `getChatMember` se check karta hai.
   Channel join hai to ✅ **Verified**.
4. Verified hone ke baad hi wo apne group/channel me bot add kar sakta hai aur
   **kisi bhi group/channel me bot ka vote (reaction) use kar sakta hai**.
5. Agar bot channel ka admin hai aur user channel join karta hai, to **auto-verify**
   bhi ho jata hai (private DM me confirmation aata hai).

### Contact button

```
📞 Contact / Owner Details

Channel Link : https://t.me/myra_ai16
User Name    : Samir_Eraxx
```

---

## 🧠 AI brain aur bhasha

- Providers: **Groq** (fast) → **Gemini** → **DeepSeek**. Ek fail ho to agla try hota hai;
  sab fail ho to bot smart template reply deta hai — reply **kabhi miss nahi** hota.
- **Language mirror:** user jis bhasha/script me likhe, bot usi me jawab deta hai
  (Hindi, Urdu, Nepali, Bengali, English, Hinglish, Arabic, Tamil… sab).
- **Voice → text:** voice / audio / video-note Groq Whisper se transcribe hota hai,
  phir usi baat ka jawab milta hai.
- **Identity:** "tum kon ho / tera boss kaun / kisne banaya" par bot pakka jawab deta hai:
  - Boss: *Mujhe Samir Boss Ne Build Kiya he unka tg username : @Samir_Eraxx*
  - Bot: *Meh ek program kiya hua Telegram bot hu jo Nepal ka Samir Boss ne build kiya. Username : @Samir_Eraxx*

---

## 🎭 Reaction kaise chunte hain

Message ka text padh kar category detect hoti hai, phir us category ke emoji pool se
**1 se 3** reactions lagte hain (`REACTIONS_PER_MESSAGE`, `MAX_REACTIONS` se control).

| Mood | Emoji pool | Example trigger |
|---|---|---|
| 😂 Funny | 😂 🤣 😅 😁 😆 | `mazak`, `joke`, `haha`, `lol`, `चुटकुला`, message me 😂 |
| 🎉 Congrats | 🎉 🎊 🥳 👏 🏆 | `badhai`, `congrats`, `mubarak` |
| ❤️ Love | ❤️ 🥰 😍 💕 💘 | `pyaar`, `love`, `jaan`, `dil` |
| 😡 Angry | 😡 🤬 👎 😤 | `gussa`, `hate`, `bakwas` |
| 😢 Sad | 😢 😭 💔 🥺 | `dukh`, `rona`, `heartbroken` |
| 🤯 Wow | 🤯 😱 😮 💥 | `omg`, `wow`, `arre`, `shocking` |
| 🙏 Thanks | 🙏 ❤️ 🤝 👍 | `thank`, `shukriya`, `dhanyavad` |
| 👋 Greet | 👋 😊 🫶 🙂 | `hi`, `hello`, `namaste`, `gm` |
| 🔥 Hype | 🔥 ⚡ 🚀 💥 🎯 | `fire`, `op`, `zabardast`, `dhamaka` |
| 👍 Praise | 👍 👏 🙌 💯 ⭐ 🏅 | `good`, `nice`, `badhiya`, `mast` |
| 🤔 Think | 🤔 👀 🧐 🤨 | `kya`, `kaise`, `kyun`, `why` |
| 😐 Neutral | 👍 🔥 ❤️ 👏 💯 | koi keyword na mile |

**Rule:** hansne wale emoji (`😂 🤣 😅 😁 😆`) sirf **funny** category me hi allowed hain.
Kisi serious / sad / normal message par wo kabhi nahi lagte.

Voice note, video, photo, sticker, document, poll, dice, location par bhi reaction hota hai
(jaise voice → 🎧 🔥 ❤️, video → 🔥 🎬 👀, poll → 🤔 👀 💯).
Voice/audio/video-note ka **transcript** Groq Whisper se nikal kar us baat ka AI reply bhi
diya jata hai.

---

## 🛠 Commands

**Sabke liye**
| Command | Kaam |
|---|---|
| `/start` | Welcome + verify + add to group + contact |
| `/verify` | Channel join verify |
| `/contact` | Channel link + owner username |
| `/stickers` | Sticker pool ka count |
| `/react 🔥` | Kisi message ko **reply** karke bot se vote lagwayein (sirf verified users) |
| `/help` | Poori help |
| `/myid` | Aapki Telegram ID |
| `/chatid` | Current chat ki ID |

**Group admin / owner**
| Command | Kaam |
|---|---|
| `/reactall on` | Is group ke **sabhi** users ke messages par react |
| `/reactall off` | Sirf **verified users** ke messages par react |
| `/sendmode on|off` | Triple mode (💬 + 😀 + 🎭) on/off |
| `/addsticker` | Kisi sticker ko reply karke pool me add |
| `/settings` | Is chat ki current setting |

**Owner only** (`.env` me `OWNER_ID`)
| Command | Kaam |
|---|---|
| `/stats` | Users, verified, chats, reactions count |
| `/broadcast <text>` | Sabhi verified users ko message |
| `/loadstickers <pack>` | Poora public sticker pack load (jaise `AnimatedEmojies`) |
| `/clearstickers` | Sticker pool clear |

> 🧠 AI replies ke liye `/stats` me `AI replies OK/Fail` dikhta hai. Groq free-tier
> ka limit ~20 req/min hai — limit cross ho to bot **smart template reply** use karta hai
> (reply kabhi rukta nahi).

Default behaviour: **owner sabhi messages par**, verified users apne messages par,
baaki logon par sirf tab jab `/reactall on` ho. Ye `bot.py` ke `user_allowed()`
function me aasani se badla ja sakta hai.

---

## ⚠️ Zaroori baatein

- **Privacy mode OFF** karein (BotFather → `/setprivacy` → Disable), warna bot ko
  group ke normal messages nahi milte. Alternative: bot ko group me **admin** banayein.
- Channel post par reaction ke liye bot ko channel me **admin** hona chahiye.
- Telegram ek message par ek user ki taraf se **limited reactions** allow karta hai.
  Isliye bot pehle 2-3 reactions try karta hai; agar Telegram reject kare to
  automatically **1 reaction** par fallback ho jata hai (code me already handled).
- Bot apne khud ke messages par react nahi karta, aur doosre bots ko ignore karta hai.
- `setMessageReaction` **paid/star reactions** support nahi karta — sirf normal emoji.
- Flood se bachne ke liye har chat me thoda delay (`REACT_DELAY_MIN`/`MAX`) hai aur
  `RetryAfter` (flood wait) handle hota hai.

---

## 🧪 Test / troubleshooting

```bash
# Sirf reaction engine test karein
python3 reactions.py

# Syntax check
python3 -m py_compile bot.py reactions.py storage.py

# Logs dekhein
tail -f logs/bot.log
```

| Problem | Solution |
|---|---|
| Bot group me react nahi karta | BotFather me privacy **off** karein ya bot ko group **admin** banayein |
| Verify hamesha fail | Bot ko channel me **admin** banayein; public channel ka username sahi ho |
| `InvalidToken` | `.env` me `BOT_TOKEN` galat/khaali hai |
| `Conflict: terminated by other getUpdates` | Wahi bot do jagah chal raha hai — ek band karein |
| `TimedOut` / connection timeout | Network api.telegram.org block kar raha ho to `.env` me `TELEGRAM_API_IP=149.154.166.110` daal kar restart karein |
| Reaction nahi lagta, koi error nahi | Us chat me bot ke paas reaction permission na ho, ya message service message ho |
| Channel me reply/sticker fail: `Need administrator rights` | Channel me bot ko **admin + Post Messages** permission dein (reaction ke liye admin zaroori nahi, par post/sticker ke liye hai) |

---

Made for **Myra AI** · Channel: <https://t.me/myra_ai16> · Owner: **Samir_Eraxx**
