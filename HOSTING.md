# ☁️ 24/7 Hosting Guide (Render / Railway)

Is guide ke baad bot **cloud par** chalega — aapka phone band ho, data off ho,
bot phir bhi chalta rahega. Bas ek baar host karna hai.

> ⚠️ **Sach:** bot ko internet chahiye hi chahiye (Telegram se baat karne ke liye).
> Lekin cloud host hone ke baad **aapke phone ke internet/data ki zarurat nahi**.

---

## 0) Pehle ye ready rakho

- GitHub account (free) — <https://github.com>
- Render account (free) — <https://render.com> (GitHub se login kar lena)
- Bot token: `.env` file me `BOT_TOKEN`
- AI keys: `GROQ_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`

**`.env` file kabhi GitHub par upload mat karna.** Secrets Render dashboard me daalenge.

---

## 1) GitHub par project daalo

### Aasan tareeka (bina command)
1. GitHub → **New repository** → naam `samir-telegram-bot` → **Create repository**
2. **Add file → Upload files**
3. Ye files upload karo (`.env` NAHI):
   ```
   bot.py  ai.py  reactions.py  storage.py
   health.py  start.sh  Dockerfile  render.yaml
   requirements.txt  README.md  .env.example
   ```
4. **Commit changes**

### Termux se (agar git aata hai)
```bash
cd /sdcard/Samir_2027Tg
git init
git add bot.py ai.py reactions.py storage.py health.py start.sh \
        Dockerfile render.yaml requirements.txt README.md .env.example
git commit -m "Telegram reaction bot"
git branch -M main
git remote add origin https://github.com/<TUMHARA-USERNAME>/samir-telegram-bot.git
git push -u origin main
```
Password ki jagah GitHub **Personal Access Token** use karna.

---

## 2) Render par deploy (free)

1. <https://render.com> → **Get Started** → **GitHub** se login
2. **New +** → **Web Service**
3. Apna repo `samir-telegram-bot` select karo → **Connect**
4. Settings:
   - **Name:** `samir-telegram-bot`
   - **Region:** Singapore (paas)
   - **Runtime:** Docker (khud detect ho jayega)
   - **Instance Type:** **Free**
5. Neeche **Environment Variables** me ye daalo:

| Key | Value |
|---|---|
| `BOT_TOKEN` | apna bot token |
| `OWNER_ID` | `8126537829` |
| `CHANNEL_USERNAME` | `@myra_ai16` |
| `CHANNEL_LINK` | `https://t.me/myra_ai16` |
| `OWNER_USERNAME` | `Samir_Eraxx` |
| `AI_ENABLED` | `1` |
| `AI_PROVIDER_ORDER` | `groq,gemini,deepseek` |
| `GROQ_API_KEY` | apni Groq key |
| `GEMINI_API_KEY` | apni Gemini key |
| `DEEPSEEK_API_KEY` | apni DeepSeek key |
| `AI_STT_MODEL` | `whisper-large-v3-turbo` |
| `TEXT_REPLY_ENABLED` | `1` |
| `STICKER_REPLY_ENABLED` | `0` |
| `WELCOME_ENABLED` | `1` |
| `GOODBYE_ENABLED` | `1` |
| `LOG_LEVEL` | `INFO` |

6. **Create Web Service** → logs dekho. Ye line aaye to bot live hai:
   ```
   ✅ Connected as @samir736391_bot
   ```
7. Upar jo URL mile (`https://samir-telegram-bot.onrender.com`) browser me kholo —
   `Samir bot OK` dikhna chahiye.

> `render.yaml` repo me hai, to **New + → Blueprint** se bhi ek click me deploy ho sakta hai.

---

## 3) Bot ko sota mat rehne do (ZAROORI)

Render free service **15 min inactivity** ke baad sleep ho jaati hai. Isliye free
monitor se har 5 min ping karo:

1. <https://uptimerobot.com> → free account
2. **Add New Monitor** → type **HTTP(s)**
3. URL: `https://samir-telegram-bot.onrender.com`
4. Interval: **5 minutes**
5. Save

Ab bot 24/7 jagta rahega (Render free 750 hours/month deta hai — ek mahine me
lagbhag 744 hours, itna kaafi hai).

---

## 4) Railway par deploy (alternative)

1. <https://railway.app> → GitHub se login
2. **New Project → Deploy from GitHub repo** → apna repo chuno
3. **Variables** tab me wahi env variables daalo (upar wali table)
4. Deploy → logs me `Connected as @samir736391_bot` dekho

> Railway par free trial credit hota hai, phir paid. Render free zyada der tak free rehta hai.

---

## 5) Local bot band karo (warna conflict)

Cloud deploy hone ke baad phone wala bot band karna zaroori hai, warna dono
`getUpdates` karenge aur error aayega:

```bash
kill 9299          # ya: ps aux | grep bot.py  → PID dekho → kill <PID>
```

---

## 6) BotFather + channel setup (agar pehle nahi kiya)

1. **@BotFather → `/setprivacy` → bot select → Disable**
2. Bot ko group/channel me **admin** banao (channel me **Post Messages** permission)
3. Bot ko group/channel me dobara add/check karo

---

## 7) Data / database ka note

Render free me filesystem **temporary** hota hai. Matlab har deploy/restart par:

- Users / verification / chat settings reset ho sakte hain
- **599 stickers auto-load ho jayenge** (pack se) — stickers ka nuksaan nahi
- Auto-reaction sab users par phir bhi chalta rahega

Permanent data chahiye to:
- Render **Disks** (paid) add karo → mount path `/app/data`
- Env variable: `DB_PATH=data/bot.db`

---

## 8) Code update kaise karein

1. File edit karo (jaise `bot.py`)
2. GitHub par push karo
3. Render khud **auto-deploy** kar dega

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Deploy fail: `BOT_TOKEN` nahi mila | Render → Environment → `BOT_TOKEN` daalo |
| `Conflict: terminated by other getUpdates` | Phone/local bot band karo (`kill <PID>`) |
| Bot reply nahi karta | UptimeRobot ping check karo; logs me `Connected` dekho |
| `Need administrator rights in channel` | Channel me bot admin + Post Messages do |
| Group me normal messages nahi dikhte | BotFather privacy **Disable** |
| Free service baar baar sleep | UptimeRobot 5-min ping add karo |

---

## 🔒 Security

- `.env` kabhi GitHub/WhatsApp par share mat karo
- Token leak ho jaye to BotFather → `/revoke` → naya token → Render me update
