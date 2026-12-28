TOKEN = "DBHBAH0EEOEMNAHFZFVFJBEJZPDRVSHJKXZEZIPTRZYQKNNVAOUVGKOXLGUKOAUZ"  # توکن ربات را بین دو علامت نقل‌قول بگذار

"""WORLD WAR MANAGER | Python 3.12
python -m pip install rubka==8.1.14 Pillow aiohttp
python world_war_manager.py
"""

import asyncio
import logging
import os
import re
import random
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path

import aiohttp

FONT_HELP = """✦ فونت متنی
برای دیدن ۸ مدل بنویس «فونت سلام» یا «فونت World War».
برای کپی یک مدل، شماره‌اش را قبل از متن بگذار، مثل «فونت ۲ سلام».
حداکثر ۶۰ نویسه"""

LATIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
# Uppercase, lowercase and digit blocks in Unicode.
STYLES = (
    ("𝐀", "𝐚", "𝟎"),
    ("𝑨", "𝒂", "𝟬"),
    ("𝓐", "𝓪", "𝟶"),
    ("𝕬", "𝖆", "𝟎"),
    ("𝙰", "𝚊", "𝟶"),
    ("𝗔", "𝗮", "𝟬"),
    ("𝘼", "𝙖", "𝟬"),
    ("Ａ", "ａ", "０"),
)
MAPS = [
    str.maketrans(
        LATIN,
        "".join(
            chr(ord(base) + i) for base, n in zip(row, (26, 26, 10)) for i in range(n)
        ),
    )
    for row in STYLES
]
FRAMES = [
    ("", ""),
    ("『 ", " 』"),
    ("꧁ ", " ꧂"),
    ("✦ ", " ✦"),
    ("༺ ", " ༻"),
    ("♡ ", " ♡"),
    ("♛ ", " ♛"),
    ("⟡ ", " ⟡"),
]
JOINS = re.compile(
    r"([بپتثجچحخسشصضطظعغفقکكگلمهنیيئ])(?=[اآأإبپتثجچحخدذرزژسشصضطظعغفقکكگلمهنوؤیيئ])"
)


def styled(text, index):
    value = text.translate(MAPS[index])
    if re.search("[آ-ی]", text) or value == text:
        if index in (0, 3, 6):
            value = JOINS.sub(lambda m: m[1] + ("ــ" if index == 6 else "ـ"), value)
        if index == 0 and value == text:
            return f"• {value} •"
        left, right = FRAMES[index]
        value = left + value + right
    return value


def font_reply(text):
    pieces = text.split(maxsplit=1)
    if len(pieces) < 2:
        return FONT_HELP
    content = pieces[1].strip()
    match = re.fullmatch(r"([1-8۱-۸١-٨])\s+(.+)", content, re.DOTALL)
    if match:
        content = match[2]
    content = " ".join(content.split())
    if not content or len(content) > 60:
        return FONT_HELP
    if match:
        return styled(content, int(match[1]) - 1)
    return (
        "✦ فونت متنی\n\n"
        + "\n\n".join(f"{n}  ┊  {styled(content, i)}" for i, n in enumerate("۱۲۳۴۵۶۷۸"))
        + "\n\nبرای کپی مدل دوم بنویس «فونت ۲ "
        + content
        + "»."
    )


ACTIVATE = {"/start", "فعال"}
DEACTIVATE = {"غیر فعال", "غیرفعال"}
LOCK = {"بستن گروه", "قفل گروه", "گروه بسته", "ببند گروه"}
UNLOCK = {"باز کردن گروه", "بازکردن گروه", "باز گروه", "گروه باز", "باز کن گروه"}
POLL_HELP = """📊 ساخت رأی‌گیری
نظرسنجی امشب بازی کنیم؟ | بله | خیر
چالش بهترین تیم؟ | آبی | قرمز
کوییز حاصل ۳ × ۴؟ | ۱۰ | ۱۲ | ۱۴ | ۲

در کوییز، عدد آخر شماره گزینه درست از ۱ است. ربات پیام دستور کوییز را حذف می‌کند تا جواب دیده نشود.
برای سؤال آماده فقط «کوییز» یا «چالش» بفرست.
برای پایان، روی رأی‌گیری ریپلای کن و بنویس «پایان نظرسنجی»."""
CHALLENGES = (
    (
        "چالش امروز گروه چی باشه؟",
        ["معمای سرعتی", "داستان سه‌کلمه‌ای", "حدس فیلم با ایموجی"],
    ),
    (
        "برای دور بعد کدوم رو انتخاب می‌کنی؟",
        ["اطلاعات عمومی", "فوتبال", "ریاضی", "سینما"],
    ),
    (
        "فقط یکی رو می‌تونی انتخاب کنی!",
        ["سفر در زمان", "نامرئی شدن", "پرواز", "ذهن‌خوانی"],
    ),
    ("بهترین زمان مسابقه بعدی؟", ["ظهر", "عصر", "شب"]),
)
QUIZZES = (
    ("بزرگ‌ترین سیاره منظومه شمسی کدام است؟", ["زحل", "مشتری", "نپتون", "زمین"], 1),
    ("سراینده شاهنامه کیست؟", ["فردوسی", "سعدی", "حافظ", "نظامی"], 0),
    ("نماد شیمیایی طلا چیست؟", ["Ag", "Fe", "Au", "Al"], 2),
    ("کدام شهر به نصف جهان معروف است؟", ["شیراز", "تبریز", "تهران", "اصفهان"], 3),
    ("کدام عدد اول است؟", ["۲۱", "۲۳", "۲۵", "۲۷"], 1),
    ("بزرگ‌ترین اقیانوس زمین کدام است؟", ["آرام", "اطلس", "هند", "منجمد شمالی"], 0),
)
POLL_END = {
    "پایان نظرسنجی",
    "بستن نظرسنجی",
    "پایان کوییز",
    "پایان چالش",
    "پایان نظر سنجی",
    "بستن نظر سنجی",
}


def normalize(text):
    text = re.sub(
        r"[\u061c\u200b\u200d-\u200f\u202a-\u202e\u2066-\u2069\ufeffـ]", "", text
    )
    return " ".join(
        text.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ").split()
    )


ALIASES = {
    "/ban": "بن",
    "/unban": "آن بن",
    "/warn": "اخطار",
    "/warns": "اخطارها",
    "/clearwarn": "پاک اخطار",
    "/mute": "سکوت",
    "/unmute": "رفع سکوت",
    "/del": "حذف",
    "/promote": "اضافه کردن ادمین",
    "/demote": "حذف ادمین",
    "/admins": "لیست ادمین ها",
    "/check": "نقش من",
    "/id": "شناسه",
    "/lock": "بستن گروه",
    "/unlock": "باز کردن گروه",
    "افزودن آدمین": "اضافه کردن ادمین",
    "حذف آدمین": "حذف ادمین",
    "اضافه کردن آدمین": "اضافه کردن ادمین",
    "افزودن ادمین": "اضافه کردن ادمین",
    "اضافه ادمین": "اضافه کردن ادمین",
    "ارتقا": "اضافه کردن ادمین",
    "افزودن مدیر": "اضافه کردن ادمین",
    "حذف مدیر": "حذف ادمین",
    "عزل": "حذف ادمین",
    "اخطار ها": "اخطارها",
    "تعداد اخطار": "اخطارها",
    "پاک کردن اخطار": "پاک اخطار",
    "پاک اخطارها": "پاک اخطار",
    "پاک اخطار ها": "پاک اخطار",
    "حذف اخطار": "پاک اخطار",
    "لغو سکوت": "رفع سکوت",
    "رفع بن": "آن بن",
    "آنبن": "آن بن",
    "انبن": "آن بن",
    "ان بن": "آن بن",
    "عیب یابی": "نقش من",
    "عیبیابی": "نقش من",
    "نقشم": "نقش من",
    "راهنمای کامل": "راهنما",
}


def command(raw):
    cmd = normalize(raw)
    if cmd.startswith("/"):
        head, _, tail = cmd.partition(" ")
        cmd = (ALIASES.get(head.lower(), head.lower()) + " " + tail).strip()
    if re.fullmatch(
        r"(لیست|لیبست|فهرست) ?(ادمین|آدمین|مدیر)( ?ها|ان)?", cmd
    ) or cmd in {"ادمین ها", "ادمینها", "مدیران"}:
        return "لیست ادمین ها"
    return ALIASES.get(cmd, cmd)


UNKNOWN_REPLY = "پیام اصلی در دسترس ربات نیست. روی پیام تازهٔ عضو پاسخ بده یا از شماره داخلی مثل «اخطار #۱۲» استفاده کن. در BotFather دریافت همه پیام‌ها را روشن کن."
ACCESS = "🔐 این دستور ویژه مدیران ربات است. «نقش من» را بفرست. مالک ربات می‌تواند با ریپلای «افزودن ادمین» به تو دسترسی بدهد."


def poll_command(text):
    return re.fullmatch(r"(نظر\s*سنجی|کوییز|کویز|چالش)(?:[\s|｜]+(.+))?", text)


def poll_data(kind, raw):
    quiz = kind in {"کوییز", "کویز"}
    if not raw:
        if quiz:
            return random.choice(QUIZZES)
        if kind == "چالش":
            question, options = random.choice(CHALLENGES)
            return question, options, None
        raise ValueError
    parts = [part.strip() for part in re.split(r"[|｜]", raw)]
    question = parts.pop(0)
    answer = None
    if quiz:
        if not parts or not re.fullmatch(r"\d{1,2}", parts[-1]):
            raise ValueError
        answer = int(parts.pop()) - 1
        if not 0 <= answer < len(parts):
            raise ValueError
    if not (
        1 <= len(question) <= 200
        and 2 <= len(parts) <= 10
        and all(1 <= len(x) <= 80 for x in parts)
        and len({x.casefold() for x in parts}) == len(parts)
    ):
        raise ValueError
    return question, parts, answer


NAME = "『 𝐖𝐎𝐑𝐋𝐃 𝐖𝐀𝐑 𝐌𝐀𝐍𝐀𝐆𝐄𝐑 』"
WELCOME = "🌍 به جمع ما خوش اومدی!\n\nبرای آشنایی با گروه «راهنما» رو بفرست.\nاینجا لینک و آیدی نفرست تا اخطار نگیری."
HELP = (
    NAME
    + """

برای دیدن آموزش، یکی از این‌ها را بفرست
👤 راهنما پروفایل
🛡 راهنما مدیریت
🔒 راهنما گروه
👑 راهنما ادمین
📊 راهنما نظر سنجی
🎨 راهنما فونت
⚙️ راهنما نصب"""
)

GUIDES = {
    "پروفایل": """👤 پروفایل و آمار
پروفایلم یا /profile ← آیدی، لقب، رتبه و فعالیت
آمارم ← آمار شخصی کوتاه
آمار گروه یا /stats ← پیام‌ها، فعالیت و سه عضو برتر
تنظیم لقب فرمانده  •  حذف لقب  •  اخطارهای من
شناسه یا /id ← شناسه خودت یا صاحب پیام ریپلای‌شده

اگر آیدی عمومی نمایش داده نشد، در خصوصی ربات /profile بفرست و دوباره در گروه «پروفایلم» را امتحان کن. فقط آیدی عمومی دریافتی از روبیکا قابل نمایش است. نتیجهٔ خصوصی تا ۲۴ ساعت برای پروفایل گروه‌ها استفاده می‌شود.""",
    "مدیریت": """🛡 مدیریت با ریپلای
مدیر ربات روی پیام عضو «پاسخ» بزند و یک دستور بفرستد
بن یا /ban  •  آن بن یا /unban
اخطار یا /warn  •  اخطارها یا /warns
پاک اخطار یا /clearwarn  •  حذف یا /del
سکوت یا /mute  •  سکوت ۳۰ برای ۳۰ دقیقه
رفع سکوت یا /unmute

روی اعلان بن هم می‌توانی «آن بن» بفرستی. روی اعلان اخطار از «اخطارها»، «پاک اخطار» یا «بن» استفاده کن.
لیست سیاه ← بن‌های ثبت‌شدهٔ ربات
لیست سکوت ← اعضای ساکت و زمان باقی‌مانده
بدون ریپلای از شماره داخلی همان گروه استفاده کن. نمونه‌ها
آن بن #۱۲
رفع سکوت #۱۲
اخطار #۱۲
برای شناسه واقعی، «آن بن شناسه» بدون # را بفرست.""",
    "گروه": """🔒 کنترل گروه
فعال یا /start ← اولین فرستنده مالک ربات گروه می‌شود.
غیر فعال ← ربات متوقف و قفل برداشته می‌شود. فقط مدیران ربات می‌توانند دوباره فعالش کنند.
بستن گروه یا /lock ← حذف پیام‌های جدید اعضای عادی
باز کردن گروه یا /unlock ← برداشتن قفل
وضعیت گروه ← وضعیت قفل
قوانین ← لینک و آیدی یک اخطار دارند. اخطار سوم باعث درخواست بن می‌شود.""",
    "ادمین": """👑 تنظیمات مالک
روی پیام عضو ریپلای کن
افزودن ادمین یا /promote
حذف ادمین یا /demote
لیست ادمین یا /admins ← مدیران ربات در همین گروه
نقش من یا /check ← بررسی دسترسی خودت

خوشامد روشن  •  خوشامد خاموش
تنظیم خوشامد به جمع ما خوش اومدی!
اگر ورود عضو گزارش نشود، ربات با اولین پیام مجاز خوشامد می‌گوید.""",
    "نظرسنجی": POLL_HELP
    + "\n۲ تا ۱۰ گزینهٔ متفاوت بنویس. بدون ریپلای، آخرین رأی‌گیری باز پایان می‌یابد.",
    "فونت": FONT_HELP,
    "نصب": """⚙️ راه‌اندازی و عیب‌یابی
در BotFather روبیکا «دریافت همه پیام‌های کانال و گروه» را روشن کن. ربات را با دسترسی ارسال، حذف پیام و مسدود کردن اعضا مدیر کن.
اولین نفر در گروه «فعال» یا /start بفرست. برای بررسی نقش و تشخیص پیام، روی پیام تازهٔ عضو /check بفرست.
اگر فقط دستورهای انگلیسی می‌رسند، تنظیم دریافت همه پیام‌ها را بررسی کن.""",
}


def guide(cmd):
    if cmd in {"راهنما", "/help", "راهنمای کامل"}:
        return HELP
    match = re.fullmatch(r"(?:راهنمای?|/help)\s+(.+)", cmd)
    if not match:
        return None
    topic = match[1].replace(" ", "")
    aliases = {
        "کوییز": "نظرسنجی",
        "کویز": "نظرسنجی",
        "چالش": "نظرسنجی",
        "آمار": "پروفایل",
        "امار": "پروفایل",
        "آمارگروه": "پروفایل",
        "پروفایلم": "پروفایل",
        "لقب": "پروفایل",
        "آیدی": "پروفایل",
        "بن": "مدیریت",
        "اخطار": "مدیریت",
        "سکوت": "مدیریت",
        "لیستسیاه": "مدیریت",
        "لیستسکوت": "مدیریت",
        "قفل": "گروه",
        "فعال": "گروه",
        "خوشامد": "ادمین",
        "مالک": "ادمین",
        "عیبیابی": "نصب",
    }
    return GUIDES.get(aliases.get(topic, topic), HELP)


def public_handle(*sources):
    for item in sources:
        if isinstance(item, dict):
            for key in ("username", "user_name", "sender_username"):
                raw = item.get(key)
                if isinstance(raw, str):
                    value=raw.strip().removeprefix("@")
                    if re.fullmatch(r"[a-zA-Z0-9_]{1,64}",value) and value.lower() not in {"none","null"}:
                        return "@"+value
    return ""


def typography(text):
    """Rubika indexes formatted spans in UTF-16 code units."""
    parts = []
    offset = 0
    for i, line in enumerate(text.splitlines(keepends=True)):
        heading = line.rstrip()
        if i and not heading.startswith(
            (
                "🚀 راه",
                "🔧 اگر",
                "🔐 کنترل",
                "🎨 فونت",
                "📊 رأی",
                "👤 حساب من",
                "💬 امکانات گروه",
                "🛡 مدیریت با ریپلای",
                "👑 تنظیمات مالک",
                "🛡 مدیران ربات",
                "⛔ ",
                "❌ ",
            )
        ):
            heading = (
                heading.partition(" • ")[0]
                if " • " in heading and len(heading.partition(" • ")[0]) < 22
                else ""
            )
        if heading and len(parts) < 16:
            parts.append(
                {
                    "type": "Bold",
                    "from_index": offset,
                    "length": len(heading.encode("utf-16-le")) // 2,
                }
            )
        offset += len(line.encode("utf-16-le")) // 2
    return {"meta_data_parts": parts}


ROLES = {"اضافه کردن ادمین", "حذف ادمین"}
COMMANDS = ROLES | {
    "بن",
    "آن بن",
    "اخطار",
    "اخطارها",
    "پاک اخطار",
    "سکوت",
    "رفع سکوت",
    "حذف",
}
BLOCK = re.compile(
    r"@\s*[a-z0-9_]+|(?:https?|ftp|rubika|tg):\s*/|www\s*\.|"
    r"(?:[a-z0-9\-]|[\u0621-\u064a]){1,63}\.(?:[a-z]{2,63}|ایران)(?![a-z0-9])",
    re.IGNORECASE,
)


def violation(msg):
    raw = unicodedata.normalize("NFKC", msg.get("text") or "")
    text = "".join(c for c in raw if unicodedata.category(c) != "Cf").replace("。", ".")
    parts = (msg.get("metadata") or {}).get("meta_data_parts") or []
    return bool(BLOCK.search(text)) or any(
        p.get("link_url")
        or str(p.get("type")).lower() in {"link", "url", "mention", "mentiontext"}
        for p in parts
    )


class RubikaFailure(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__(str(status))


def checked(res):
    if not isinstance(res, dict) or res.get("status") != "OK":
        raise RubikaFailure(
            res.get("status") if isinstance(res, dict) else "NO_RESPONSE"
        )
    data = res.get("data")
    if (
        data is False
        or res.get("success") is False
        or (isinstance(data, dict) and data.get("success") is False)
    ):
        raise RubikaFailure("REJECTED")
    return data if isinstance(data, dict) else {}


def failure_reason(error):
    return {
        "INVALID_ACCESS": "مجوز مسدود کردن اعضا را به ربات بده. مالک و مدیران روبیکا قابل بن نیستند.",
        "INVALID_INPUT": "شناسه یا درخواست پذیرفته نشد. روی پیام تازهٔ عضو جواب بده.",
        "TOO_REQUESTS": "درخواست‌ها زیاد بوده‌اند. کمی بعد دوباره امتحان کن.",
        "TOO_REQUEST": "درخواست‌ها زیاد بوده‌اند. کمی بعد دوباره امتحان کن.",
    }.get(getattr(error, "status", None), "دسترسی ربات، وضعیت عضو و اتصال را بررسی کن.")


class Manager:
    def __init__(self, bot, group, owner, bot_id, path):
        self.directory=None
        self.bot, self.group, self.owner, self.bot_id = bot, group, owner, bot_id
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(uid TEXT PRIMARY KEY, admin INTEGER DEFAULT 0,
            warns INTEGER DEFAULT 0, muted INTEGER DEFAULT 0, greeted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS messages(mid TEXT PRIMARY KEY, uid TEXT, flagged INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS message_author ON messages(uid);
        CREATE TABLE IF NOT EXISTS profiles(
            number INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT UNIQUE NOT NULL,
            nickname TEXT DEFAULT '', name TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS blocked(uid TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS ban_notices(mid TEXT PRIMARY KEY, uid TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS warnings_sent(mid TEXT PRIMARY KEY, uid TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS handles(uid TEXT PRIMARY KEY, handle TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS polls(mid TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
        """)
        if self.get("group", group) != group:
            raise ValueError("برای گروه جدید پایگاه داده جدا بسازید.")
        self.set("group", group)
        if not self.get("blocked_imported"):
            self.db.execute("INSERT OR IGNORE INTO blocked(uid) SELECT DISTINCT uid FROM ban_notices")
            self.set("blocked_imported","1")
        if "sent_at" not in {r[1] for r in self.db.execute("PRAGMA table_info(messages)")}:
            self.db.execute("ALTER TABLE messages ADD COLUMN sent_at INTEGER")
        self.db.execute("CREATE INDEX IF NOT EXISTS message_time ON messages(sent_at,uid)")

    def get(self, key, default=""):
        row = self.db.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))

    def user(self, uid):
        self.db.execute("INSERT OR IGNORE INTO users(uid) VALUES(?)", (uid,))
        return self.db.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone()

    def admin(self, uid):
        return uid in (self.owner, self.bot_id) or self.user(uid)["admin"]

    def number(self, uid):
        row = self.db.execute(
            "SELECT number FROM profiles WHERE uid=?", (uid,)
        ).fetchone()
        if row:
            return row[0]
        return self.db.execute("INSERT INTO profiles(uid) VALUES(?)", (uid,)).lastrowid

    async def member_label(self, uid):
        await self.ensure_name(uid)
        return self.label(uid, self.fallback_id(uid))

    def reply_target(self, msg):
        reply = msg.get("reply_to_message_id")
        if not reply:
            return None
        row = self.db.execute(
            "SELECT uid FROM messages WHERE mid=?", (str(reply),)
        ).fetchone()
        if row:
            return row[0]
        return None

    async def diagnostics(self, uid, mid, msg, target):
        role = (
            "مالک ربات"
            if uid == self.owner
            else "مدیر ربات"
            if self.admin(uid)
            else "عضو عادی"
        )
        info = "برای آزمون ریپلای، روی پیام جدید یک عضو /check بفرست."
        if msg.get("reply_to_message_id"):
            info = "✅ پیام عضو شناسایی شد." if target else UNKNOWN_REPLY
        return await self.say(
            f"🔎 بررسی دسترسی\nنقش تو • {role}\n{info}\n\nفقط مالک ربات می‌تواند با ریپلای «افزودن ادمین» دسترسی بدهد. برای بن و حذف، مجوزهای خود ربات را در گروه بررسی کن.",
            mid,
        )

    async def say(self, text, mid=None):
        attempts = [
            dict(reply_to_message_id=mid, meta_data=typography(text)),
            dict(reply_to_message_id=mid),
        ]
        if mid:
            attempts.append({})
        for index, options in enumerate(attempts):
            try:
                result = await self.bot.send_message(self.group, text, **options)
                data = checked(result)
                return data.get("message_id") or result.get("message_id")
            except Exception as exc:
                if index == len(attempts) - 1 or (
                    getattr(exc, "status", None) != "INVALID_INPUT"
                    and "INVALID_INPUT" not in str(exc).upper()
                    and type(exc).__name__ != "InvalidInputError"
                ):
                    raise

    @staticmethod
    def display_name(info):
        if not isinstance(info, dict):
            return ""
        parts = " ".join(
            x
            for x in (info.get("first_name"), info.get("last_name"))
            if isinstance(x, str)
        )
        raw = (
            parts.strip()
            or info.get("full_name")
            or info.get("display_name")
            or info.get("name")
            or info.get("sender_name")
        )
        if not isinstance(raw, str):
            return ""
        return " ".join(raw.split())[:80]

    def record_handle(self, uid, *sources):
        for info in sources:
            if not isinstance(info,dict):
                continue
            for key in ("username","user_name","sender_username"):
                raw = info.get(key)
                if not isinstance(raw,str):
                    continue
                handle=raw.strip().removeprefix("@")
                if re.fullmatch(r"[a-zA-Z0-9_]{1,64}",handle) and handle.lower() not in {"none","null"}:
                    self.db.execute("INSERT OR REPLACE INTO handles(uid,handle) VALUES(?,?)",(uid,"@"+handle))
                    return
                if raw=="":
                    self.db.execute("DELETE FROM handles WHERE uid=?",(uid,))
                    return

    def public_id(self, uid):
        row=self.db.execute("SELECT handle FROM handles WHERE uid=?", (uid,)).fetchone()
        return row[0] if row else ""

    def fallback_id(self, uid):
        return self.public_id(uid) or f"عضو شماره {self.number(uid)}"

    @staticmethod
    def sent_at(msg):
        now=int(time.time())
        try:
            stamp=int(msg.get("time") or now)
            if stamp>10**12:
                stamp//=1000
            return stamp if 0<stamp<=now else now
        except (ValueError,TypeError,OverflowError):
            return now

    def label(self, uid, default="عضو گروه"):
        row = self.db.execute(
            "SELECT name,nickname FROM profiles WHERE uid=?", (uid,)
        ).fetchone()
        values = [v for v in row or () if v and uid not in v and not violation({"text": v})]
        if row and not row[0] and self.public_id(uid):
            values.insert(0, self.public_id(uid))
        return " · ".join(dict.fromkeys(values)) or default

    async def ensure_name(self, uid):
        row = self.db.execute("SELECT name FROM profiles WHERE uid=?", (uid,)).fetchone()
        if row and row[0]:
            return
        now = time.monotonic()
        if not hasattr(self, "_name_retry"):
            self._name_retry = {}
        if self._name_retry.get(uid, 0) > now:
            return
        if len(self._name_retry) >= 512:
            self._name_retry.clear()
        self._name_retry[uid] = now + 30
        try:
            await asyncio.wait_for(self.resolve_name(uid, {}), timeout=2.5)
        except asyncio.TimeoutError:
            pass

    async def resolve_name(self, uid, msg):
        name = self.display_name(msg.get("sender")) or self.display_name(msg)
        if not name or (msg and not self.public_id(uid)):
            for method, args, key in (
                ("get_chat", (uid,), "chat"),
                ("get_chat_member", (self.group, uid), "chat_member"),
            ):
                try:
                    data = checked(
                        await asyncio.wait_for(
                            getattr(self.bot, method)(*args), timeout=2
                        )
                    )
                    info = data.get(key) or data
                    if str(info.get("chat_type", "")).lower() in {"group", "channel", "bot"}:
                        continue
                    user = info.get("user") or info
                    self.record_handle(uid,user,info)
                    name = name or self.display_name(info.get("user")) or self.display_name(
                        info
                    )
                except Exception:
                    continue
                if name and name != uid:
                    break
                name = ""
        if name:
            self.db.execute(
                "INSERT INTO profiles(name,uid) VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET name=excluded.name",
                (name, uid),
            )
        return name

    async def team(self, mid, viewer=None):
        ids = [self.owner] + [
            r[0]
            for r in self.db.execute(
                "SELECT uid FROM users WHERE admin=1 AND uid<>? ORDER BY rowid",
                (self.owner,),
            )
        ]
        # Rotate unresolved entries so unavailable profiles cannot block later names.
        missing = [
            uid for uid in ids
            if not self.db.execute(
                "SELECT 1 FROM profiles WHERE uid=? AND name<>''", (uid,)
            ).fetchone()
        ]
        if missing:
            retries = getattr(self, "_name_retry", {})
            missing.sort(key=lambda uid: retries.get(uid, 0))
            await asyncio.gather(*(self.ensure_name(uid) for uid in missing[:6]))

        def entry(uid):
            label = self.label(uid, "")[:max(38,len(self.public_id(uid)))] or "عضو"
            return f"{label}  ·  #{self.number(uid)}" + (
                "  (شما)" if uid == viewer else ""
            )

        rows = [f"▫️ {entry(uid)}" for uid in ids[1:]]
        head = (
            f"👑 مالک ربات\n{entry(self.owner)}\n\n🛡 مدیران ربات  ┃  {len(rows)} نفر\n"
        )
        foot = "\n\nشماره‌ها داخلی‌اند. فهرست مخصوص مدیران ربات در همین گروه است."
        await self.say(
            head + ("\n".join(rows[:25]) or "هنوز مدیری تعیین نشده.") + foot, mid
        )
        for start in range(25, len(rows), 25):
            await self.say("🛡 مدیران ربات\n" + "\n".join(rows[start : start + 25]), mid)

    async def group_stats(self, mid):
        now = int(time.time())
        total, authors, flagged, legacy = self.db.execute(
            """SELECT COUNT(*), COUNT(DISTINCT uid), COALESCE(SUM(flagged),0),
                      COUNT(*)-COUNT(sent_at) FROM messages"""
        ).fetchone()
        def window(seconds):
            return self.db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT uid) FROM messages WHERE sent_at BETWEEN ? AND ?",
                (now-seconds, now),
            ).fetchone()

        day, week = window(86400), window(604800)
        admins, muted, warns = self.db.execute(
            """SELECT COUNT(CASE WHEN admin=1 AND uid<>? THEN 1 END),
                      COUNT(CASE WHEN muted>? THEN 1 END), COALESCE(SUM(warns),0)
               FROM users""", (self.owner, now)
        ).fetchone()
        leaders = self.db.execute(
            "SELECT uid,COUNT(*) AS n FROM messages GROUP BY uid ORDER BY n DESC,MIN(rowid) LIMIT 3"
        ).fetchall()
        await asyncio.gather(*(self.ensure_name(row["uid"]) for row in leaders))
        podium = "\n".join(
            f"{medal} {self.label(row['uid'],self.fallback_id(row['uid']))}  •  {row['n']:,} پیام"
            for medal,row in zip(("🥇","🥈","🥉"),leaders)
        )
        note = f"\n{legacy:,} پیام بدون تاریخ فقط در آمار کل حساب شده‌اند." if legacy else ""
        await self.say(
            "📊 آمار گروه\n\n"
            f"💬 کل پیام‌ها • {total:,}\n"
            f"👥 فرستندگان متمایز • {authors:,}\n"
            f"🕒 ۲۴ ساعت اخیر • {day[0]:,} پیام از {day[1]:,} نفر\n"
            f"📅 ۷ روز اخیر • {week[0]:,} پیام از {week[1]:,} نفر\n\n"
            f"🏆 فعال‌ترین اعضا از ابتدا\n{podium}\n\n"
            f"🛡 مدیران ربات با مالک • {admins+1:,}\n"
            f"🔇 اعضای در سکوت • {muted:,}\n"
            f"⚠️ مجموع اخطارهای فعلی • {warns:,}\n"
            f"🚫 پیام‌های دارای لینک یا آیدی ثبت‌شده • {flagged:,}\n\n"
            "فقط پیام‌های ثبت‌شدهٔ همین گروه، شامل دستورها و پیام‌های حذف‌شده." + note, mid
        )

    async def profile_handle(self, uid, msg):
        handle = public_handle(msg.get("sender"), msg)
        if not handle:
            for fn, args, key in (
                ("get_chat", (uid,), "chat"),
                ("get_chat_member", (self.group, uid), "chat_member"),
            ):
                try:
                    data = checked(
                        await asyncio.wait_for(getattr(self.bot, fn)(*args), timeout=2)
                    )
                    info = data.get(key) or data
                    if str(info.get("chat_type", "")).lower() in {
                        "group",
                        "channel",
                        "bot",
                    }:
                        continue
                    if info.get("user_id") and str(info["user_id"]) != uid:
                        continue
                    handle = public_handle(info.get("user"), info)
                    if handle:
                        break
                except Exception:
                    continue
        if handle:
            self.record_handle(uid, {"username": handle})
            return handle
        if self.directory is not None:
            row = self.directory.execute(
                "SELECT handle FROM public_handles WHERE bot=? AND uid=? AND saved>?",
                (self.bot_id, uid, int(time.time()) - 86400),
            ).fetchone()
            if row:
                return row[0]
        return self.public_id(uid)

    async def stats(self, uid, mid, msg, detailed=False):
        number = self.number(uid)
        nickname = self.db.execute(
            "SELECT nickname FROM profiles WHERE uid=?", (uid,)
        ).fetchone()[0]
        handle = await self.profile_handle(uid, msg)
        count = self.db.execute(
            "SELECT COUNT(*) FROM messages WHERE uid=?", (uid,)
        ).fetchone()[0]
        member = self.user(uid)
        role = (
            "مالک" if uid == self.owner else "مدیر ربات" if member["admin"] else "عضو"
        )
        lines = [
            NAME + "\n🎖 پروفایل من" if detailed else "📊 آمار من در گروه",
            "",
            f"🆔 آیدی • {handle or 'روبیکا آیدی عمومی نفرستاد'}",
            f"🏷 لقب • {nickname or 'تنظیم نشده'}",
        ]
        if uid.isdecimal():
            lines.append(f"شناسه عددی روبیکا • {uid}")
        lines.extend(
            [
                f"🔢 شماره داخلی ربات • {number}",
                f"💬 تعداد پیام‌ها • {count}",
                f"⚠️ اخطار • {member['warns']} از 3",
                f"🛡 نقش • {role}",
            ]
        )
        if detailed:
            rank = self.db.execute(
                "SELECT COUNT(*)+1 FROM (SELECT uid FROM messages GROUP BY uid HAVING COUNT(*)>?)",
                (count,),
            ).fetchone()[0]
            recent = self.db.execute(
                "SELECT COUNT(*) FROM messages WHERE uid=? AND sent_at>=?",
                (uid, int(time.time()) - 86400),
            ).fetchone()[0]
            grade = next(
                label
                for threshold, label in [
                    (20000, "فرمانده کل"),
                    (10000, "ژنرال"),
                    (5000, "سرهنگ"),
                    (3000, "سروان"),
                    (1000, "ستوان"),
                    (500, "گروهبان"),
                    (100, "سرجوخه"),
                    (0, "سرباز"),
                ]
                if count >= threshold
            )
            lines.extend(
                [
                    "",
                    f"🎖 درجه • {grade}",
                    f"🏆 رتبه در گروه • {rank}",
                    f"🕒 پیام‌های ۲۴ ساعت اخیر • {recent}",
                ]
            )
        if not handle:
            lines.append(
                "\nدر خصوصی ربات /profile بفرست، سپس دوباره در گروه امتحان کن."
            )
        return await self.say("\n".join(lines), mid)

    async def restrictions(self, muted, page, mid):
        now = int(time.time())
        if muted:
            title = "🔇 لیست سکوت"
            query = "SELECT uid,muted FROM users WHERE muted>? ORDER BY muted,uid"
            params = (now,)
            hint = "برای لغو، مثلاً «رفع سکوت #۱۲» بفرست."
        else:
            title = "⛔ لیست سیاه"
            query = "SELECT uid,0 FROM blocked ORDER BY rowid DESC"
            params = ()
            hint = "فقط بن‌های ثبت‌شدهٔ این ربات. برای لغو، مثلاً «آن بن #۱۲» بفرست."
        total = self.db.execute(
            "SELECT COUNT(*) FROM (" + query + ")", params
        ).fetchone()[0]
        if not total:
            return await self.say(title + "\nفهرست خالی است.", mid)
        pages = (total + 14) // 15
        if not 1 <= page <= pages:
            return await self.say(f"شماره صفحه را بین ۱ و {pages} انتخاب کن.", mid)
        rows = self.db.execute(
            query + " LIMIT 15 OFFSET ?", params + ((page - 1) * 15,)
        ).fetchall()
        lines = [f"{title}  ┃  {total} نفر", f"صفحه {page} از {pages}", ""]
        for uid, until in rows:
            nick = self.db.execute(
                "SELECT nickname FROM profiles WHERE uid=?", (uid,)
            ).fetchone()
            display = self.public_id(uid) or (nick and nick[0]) or "عضو"
            part = f"#{self.number(uid)}  •  {display}"
            if muted:
                if until >= 2**62:
                    part += "  ┃  تا لغو"
                else:
                    minutes = (until - now + 59) // 60
                    days, minutes = divmod(minutes, 1440)
                    hours, minutes = divmod(minutes, 60)
                    part += "  ┃  " + " و ".join(
                        f"{n} {unit}"
                        for n, unit in [
                            (days, "روز"),
                            (hours, "ساعت"),
                            (minutes, "دقیقه"),
                        ]
                        if n
                    )
            lines.append(part)
        lines.extend(["", hint])
        if page < pages:
            lines.append(f"صفحه بعد ← {title.split(' ', 1)[1]} {page + 1}")
        return await self.say("\n".join(lines), mid)

    async def nickname(self, uid, mid, text, clear):
        value = ""
        if not clear:
            parts = text.split(maxsplit=2)
            value = " ".join(parts[2].split()) if len(parts) == 3 else ""
            if (
                not value
                or len(value) > 32
                or violation({"text": value})
                or any(
                    unicodedata.category(c).startswith("C") and c not in ("‌", "‍")
                    for c in value
                )
                or not any(unicodedata.category(c)[0] in "LNS" for c in value)
            ):
                return await self.say(
                    "لقب باید ۱ تا ۳۲ نویسه و بدون لینک یا آیدی باشد. نمونه «تنظیم لقب فرمانده»",
                    mid,
                )
        self.db.execute(
            "INSERT INTO profiles(uid,nickname) VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET nickname=excluded.nickname",
            (uid, value),
        )
        await self.say("✅ لقب حذف شد." if clear else f"🏷 لقب ثبت شد\n{value}", mid)

    async def remove(self, mid):
        try:
            checked(await self.bot.delete_message(self.group, mid))
            return True
        except Exception:
            return False

    async def welcome(self, uid, mid=None):
        user = self.user(uid)
        if self.admin(uid) or user["greeted"] or user["muted"] > time.time():
            return
        if self.get("welcome", "1") == "1":
            await self.say(self.get("template", WELCOME), mid)
        self.db.execute("UPDATE users SET greeted=1 WHERE uid=?", (uid,))

    async def ban(self, uid, prefix=""):
        name = await self.member_label(uid)
        try:
            checked(await self.bot.ban_member_chat(self.group, uid))
        except Exception as error:
            return await self.say(f"{prefix}❌ بن تأیید نشد\n{failure_reason(error)}")
        self.db.execute("INSERT OR IGNORE INTO blocked(uid) VALUES(?)",(uid,))
        notice = await self.say(
            f"{prefix}⛔ {name} بن شد\nبرای رفع بن روی همین پیام ریپلای کن و بنویس «آن بن»."
        )
        if notice:
            self.db.execute(
                "INSERT OR REPLACE INTO ban_notices(mid,uid) VALUES(?,?)",
                (str(notice), uid),
            )

    async def warn(self, uid, reason):
        self.user(uid)
        self.db.execute("UPDATE users SET warns=min(3,warns+1) WHERE uid=?", (uid,))
        count = self.user(uid)["warns"]
        note = f"⚠️ اخطار {count} از 3  ┃  {await self.member_label(uid)}\n{reason}"
        if count == 3:
            return await self.ban(uid, note + "\n\n")
        notice = await self.say(note)
        if notice:
            self.db.execute(
                "INSERT OR REPLACE INTO warnings_sent(mid,uid) VALUES(?,?)",
                (str(notice), uid),
            )

    async def poll(self, kind, raw, mid):
        try:
            question, options, answer = poll_data(kind, raw)
        except ValueError:
            return await self.say(POLL_HELP, mid)
        if answer is not None and raw and not await self.remove(mid):
            return await self.say(
                "⚠️ پیام حاوی جواب حذف نشد. آن را پاک کن و دسترسی حذف پیام را بررسی کن."
            )
        kwargs = {"type": "Regular", "is_anonymous": True}
        if answer is not None:
            kwargs.update(type="Quiz", correct_option_index=answer)
        try:
            result = await self.bot.send_poll(self.group, question, options, **kwargs)
            data = checked(result)
        except Exception:
            return await self.say(
                "⚠️ ارسال رأی‌گیری تأیید نشد. دسترسی ربات و پشتیبانی روبیکا از این نوع رأی‌گیری را بررسی کن."
            )
        pid = data.get("message_id") or result.get("message_id")
        if pid:
            self.db.execute("INSERT OR REPLACE INTO polls(mid) VALUES(?)", (str(pid),))

    async def end_poll(self, reply):
        if reply:
            row = self.db.execute(
                "SELECT mid FROM polls WHERE mid=?", (str(reply),)
            ).fetchone()
        else:
            row = self.db.execute(
                "SELECT mid FROM polls ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
        if not row:
            return await self.say("روی یک رأی‌گیری باز که همین ربات ساخته ریپلای کن.")
        try:
            checked(await self.bot.close_poll(self.group, row[0]))
        except Exception:
            return await self.say(
                "⚠️ پایان رأی‌گیری تأیید نشد. وضعیت نظرسنجی را بررسی کن."
            )
        self.db.execute("DELETE FROM polls WHERE mid=?", (row[0],))
        await self.say("✅ رأی‌گیری پایان یافت.")

    async def handle(self, update):
        if update.get("chat_id") != self.group:
            return
        kind = update.get("type")
        msg = update.get("new_message") or update.get("updated_message") or {}
        text = (msg.get("text") or "").strip()
        cmd = command(text)
        direct = (
            kind == "NewMessage"
            and not msg.get("is_edited")
            and not msg.get("forwarded_from")
            and msg.get("sender_type") not in {"Bot", "Channel", "Group"}
        )
        if self.get("enabled", "1") == "0":
            if (
                direct
                and (guide(cmd) or cmd=="نقش من")
                and self.admin(str(msg.get("sender_id") or ""))
            ):
                return await self.say(
                    "⏸ ربات غیرفعال است. برای شروع دوباره /start بفرست.\n\n" + (guide(cmd) or HELP)
                )
            if not (direct and cmd in ACTIVATE and msg.get("message_id")):
                return
            sender = str(msg.get("sender_id") or "")
            if not sender or sender == self.bot_id or not self.admin(sender):
                return
            mid = str(msg["message_id"])
            if not self.db.execute(
                "INSERT OR IGNORE INTO messages(mid,uid,sent_at) VALUES(?,?,?)", (mid, sender, self.sent_at(msg))
            ).rowcount:
                return
            self.set("enabled", "1")
            return await self.say("✅ ربات دوباره فعال شد. گروه باز است.", mid)
        event = update.get("event_data") or msg.get("event_data") or {}
        if event.get("type") in {
            "MemberJoined",
            "UserJoined",
            "AddedGroupMembers",
            "JoinedGroup",
        }:
            for uid in event.get("user_ids") or [event.get("user_id")]:
                if uid:
                    await self.welcome(str(uid))
            return
        if kind not in {"NewMessage", "UpdatedMessage"} or not msg.get("message_id"):
            return
        mid = str(msg["message_id"])
        old = self.db.execute("SELECT * FROM messages WHERE mid=?", (mid,)).fetchone()
        edit = kind == "UpdatedMessage" or msg.get("is_edited")
        if old and not edit:
            return
        uid = old["uid"] if old else str(msg.get("sender_id") or "")
        if not uid or uid == self.bot_id or msg.get("sender_type") == "Bot":
            return
        self.db.execute(
            "INSERT OR IGNORE INTO messages(mid,uid,sent_at) VALUES(?,?,?)", (mid, uid, self.sent_at(msg))
        )
        self.record_handle(uid, msg.get("sender"), msg)
        sender_name = self.display_name(msg.get("sender")) or self.display_name(msg)
        if sender_name:
            self.db.execute(
                "INSERT INTO profiles(uid,name) VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET name=excluded.name",
                (uid, sender_name),
            )
        reply_id = msg.get("reply_to_message_id")
        if not self.admin(uid):
            if self.get("locked", "0") == "1":
                if edit:
                    return
                if not await self.remove(mid):
                    if time.monotonic() >= getattr(self, "next_lock_error", 0):
                        self.next_lock_error = time.monotonic() + 60
                        await self.say(
                            "⚠️ حذف پیام تأیید نشد. دسترسی حذف پیام دیگران را بررسی کن."
                        )
                return
            if self.user(uid)["muted"] > time.time():
                if not await self.remove(mid):
                    await self.say("❌ حذف پیام کاربر ساکت تأیید نشد.")
                return
            if violation(msg):
                removed = await self.remove(mid)
                if old and old["flagged"]:
                    return
                self.db.execute("UPDATE messages SET flagged=1 WHERE mid=?", (mid,))
                status = (
                    "پیام حذف شد."
                    if removed
                    else "حذف پیام تأیید نشد. دسترسی را بررسی کنید."
                )
                return await self.warn(uid, "ارسال لینک یا آیدی ممنوع است. " + status)
        if edit:
            return
        if direct and self.admin(uid):
            if cmd in DEACTIVATE:
                self.set("locked", "0")
                self.set("enabled", "0")
                return await self.say(
                    "⏸ ربات در این گروه غیرفعال شد و قفل برداشته شد. برای بازگشت، مدیر ربات «فعال» یا /start بفرستد.",
                    mid,
                )
            if cmd in LOCK | UNLOCK:
                lock = cmd in LOCK
                self.set("locked", "1" if lock else "0")
                return await self.say(
                    "🔒 گروه بسته شد\nپیام‌های جدید اعضای عادی حذف می‌شوند. برای بازگشت بنویس «باز کردن گروه»."
                    if lock
                    else "🔓 گروه باز شد\nاعضا می‌توانند پیام بفرستند.",
                    mid,
                )
            if cmd in POLL_END:
                return await self.end_poll(msg.get("reply_to_message_id"))
            match = poll_command(cmd)
            if match:
                return await self.poll(*match.groups(), mid)
        if cmd == "وضعیت گروه":
            return await self.say(
                "🟢 ربات فعال است\n"
                + (
                    "🔒 گروه بسته است"
                    if self.get("locked", "0") == "1"
                    else "🔓 گروه باز است"
                ),
                mid,
            )
        help_text = guide(cmd)
        if help_text:
            return await self.say(help_text, mid)
        listing = re.fullmatch(
            r"(لیست سیاه|لیست سکوت|لیست بن|/blacklist|/muted)(?: (\d{1,8}))?", cmd
        )
        if listing:
            if not self.admin(uid):
                return await self.say(ACCESS, mid)
            return await self.restrictions(
                listing[1] in {"لیست سکوت", "/muted"}, int(listing[2] or 1), mid
            )
        if cmd in {"پروفایلم", "پروفایل من", "پروفایل", "/profile"}:
            return await self.stats(uid, mid, msg, detailed=True)
        uid2 = self.reply_target(msg)
        if reply_id and not uid2 and cmd in {"اخطارها", "پاک اخطار", "بن"}:
            warning = self.db.execute(
                "SELECT uid FROM warnings_sent WHERE mid=?", (str(reply_id),)
            ).fetchone()
            if warning:
                uid2 = warning[0]
        if cmd == "نقش من":
            return await self.diagnostics(uid, mid, msg, uid2)
        if cmd in {"راهنما", "/start", "/help", "فعال"}:
            return await self.say(HELP, mid)
        if cmd in {"آمار گروه", "امار گروه", "آمارگروه", "امارگروه", "/stats"}:
            return await self.group_stats(mid)
        if cmd in {"آمارم", "امارم", "آمار من", "امار من"}:
            return await self.stats(uid, mid, msg)
        if cmd in {"حذف لقب", "پاک لقب", "تنظیم لقب"} or cmd.startswith("تنظیم لقب "):
            return await self.nickname(uid, mid, text, cmd in {"حذف لقب", "پاک لقب"})
        if cmd == "شناسه":
            if reply_id and not uid2:
                return await self.say(UNKNOWN_REPLY, mid)
            target = uid2 or uid
            return await self.say(
                f"🆔 شناسه روبیکا\n{target}\n🔢 شماره داخلی گروه • #{self.number(target)}",
                mid,
            )
        if cmd == "قوانین":
            return await self.say(
                "🛡 قوانین گروه\n\nهر پیام حاوی لینک یا آیدی حذف می‌شود و یک اخطار دارد.\nبا اخطار سوم از گروه بن می‌شوی.",
                mid,
            )
        if cmd == "اخطارهای من":
            return await self.say(f"⚠️ اخطارهای من\n{self.user(uid)['warns']} از 3", mid)
        if cmd in {"لیست ادمین ها", "لیست ادمینها", "لیست مدیران"}:
            return await self.team(mid, uid)
        if cmd == "فونت" or cmd.startswith("فونت "):
            return await self.say(font_reply(text), mid)
        if not direct:
            return
        if uid == self.owner:
            if cmd.startswith("تنظیم خوشامد "):
                self.set("template", cmd.removeprefix("تنظیم خوشامد ").strip()[:1000])
                return await self.say("✅ متن خوشامد ذخیره شد.")
            if cmd in {"خوشامد روشن", "خوشامد خاموش"}:
                self.set(
                    "welcome",
                    "1" if cmd.endswith("روشن") else "0",
                )
                return await self.say("✅ " + cmd)
        by_number = re.fullmatch(r"(.+?)\s+#([0-9۰-۹٠-٩]{1,15})", cmd)
        if by_number:
            base = command(by_number[1])
            if base in COMMANDS - {"حذف"} or re.fullmatch(r"سکوت \d+", base):
                if not self.admin(uid):
                    return await self.say(ACCESS, mid)
                if reply_id:
                    return await self.say(
                        "فقط یکی را انتخاب کن، ریپلای یا شماره داخلی.", mid
                    )
                target = self.db.execute(
                    "SELECT uid FROM profiles WHERE number=?", (int(by_number[2]),)
                ).fetchone()
                if not target:
                    return await self.say("این شماره داخلی در این گروه پیدا نشد.", mid)
                uid2, cmd = target[0], base
        if uid != self.owner and (
            cmd.startswith("تنظیم خوشامد ") or cmd in {"خوشامد روشن", "خوشامد خاموش"}
        ):
            return await self.say("👑 تنظیم خوشامد فقط در اختیار مالک ربات است.", mid)
        if not self.admin(uid):
            if (
                cmd in COMMANDS | DEACTIVATE | LOCK | UNLOCK | POLL_END
                or cmd.startswith(("سکوت ", "آن بن ", "انبن ", "تنظیم خوشامد "))
                or poll_command(cmd)
            ):
                return await self.say(ACCESS, mid)
            return await self.welcome(uid, mid)
        minutes = None
        if cmd.startswith("سکوت "):
            value = cmd.split(" ", 1)[1]
            if not re.fullmatch(r"\d{1,6}", value) or not 1 <= int(value) <= 525600:
                return await self.say("زمان سکوت را بین ۱ تا ۵۲۵۶۰۰ دقیقه وارد کن.")
            minutes, cmd = int(value), "سکوت"
        if cmd in {"آن بن", "ان بن", "انبن", "آنبن", "رفع بن"}:
            cmd = "آن بن"
            notice = self.db.execute(
                "SELECT uid FROM ban_notices WHERE mid=?",
                (str(msg.get("reply_to_message_id")),),
            ).fetchone()
            if notice:
                uid2 = notice[0]
            if not uid2:
                return await self.say(
                    "روی اعلان بن ربات یا پیام قبلی عضو ریپلای کن و بنویس «آن بن».", mid
                )
        elif cmd.startswith(("آن بن ", "انبن ", "ان بن ", "آنبن ", "رفع بن ")):
            if reply_id:
                return await self.say(
                    "برای رفع بن با ریپلای فقط «آن بن» را بنویس.", mid
                )
            uid2, cmd = re.sub(r"^(?:آن بن|ان بن|انبن|آنبن|رفع بن) ", "", cmd), "آن بن"
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", uid2):
                return await self.say("شناسه معتبر وارد کن.")
        if cmd not in COMMANDS:
            return
        if cmd in ROLES and uid != self.owner:
            return await self.say("فقط مالک می‌تواند مدیر تعیین یا حذف کند.")
        if not uid2:
            return await self.say(
                UNKNOWN_REPLY
                if reply_id
                else "روی پیام عضو «پاسخ» بزن و دستور را بفرست. برای مثال «اخطار» یا «بن».",
                mid,
            )
        if uid2 in (self.owner, self.bot_id) or (self.admin(uid2) and cmd not in ROLES):
            return await self.say(
                "🛡 این کاربر محافظت شده است. مالک، مدیران ربات و خود ربات را نمی‌توان تنبیه کرد.",
                mid,
            )
        self.user(uid2)
        if cmd in ROLES:
            promote = cmd == "اضافه کردن ادمین"
            if bool(self.admin(uid2)) == promote:
                return await self.say(
                    "این عضو از قبل مدیر ربات است."
                    if promote
                    else "این عضو مدیر ربات نیست.",
                    mid,
                )
            self.db.execute(
                "UPDATE users SET admin=?,muted=0 WHERE uid=?",
                (int(cmd != "حذف ادمین"), uid2),
            )
            return await self.say(
                "🛡 مدیر جدید\n" + await self.member_label(uid2) + " به تیم مدیریت اضافه شد."
                if cmd == "اضافه کردن ادمین"
                else "🛡 تغییر مدیران\nدسترسی مدیریت "
                + await self.member_label(uid2)
                + " برداشته شد."
            )
        if cmd == "بن":
            return await self.ban(uid2)
        if cmd == "آن بن":
            try:
                checked(await self.bot.unban_chat_member(self.group, uid2))
            except Exception as error:
                return await self.say(
                    "❌ رفع بن تأیید نشد\n" + failure_reason(error), mid
                )
            self.db.execute("DELETE FROM ban_notices WHERE uid=?", (uid2,))
            self.db.execute("DELETE FROM blocked WHERE uid=?", (uid2,))
            self.db.execute(
                "UPDATE users SET warns=0,muted=0,greeted=0 WHERE uid=?", (uid2,)
            )
            return await self.say(
                f"✅ رفع بن انجام شد\n{await self.member_label(uid2)} می‌تواند برگردد. اخطارها هم پاک شدند."
            )
        if cmd == "اخطار":
            return await self.warn(uid2, "ثبت توسط مدیر")
        if cmd == "اخطارها":
            return await self.say(
                f"⚠️ وضعیت اخطارها\n{await self.member_label(uid2)} • {self.user(uid2)['warns']} از 3"
            )
        if cmd == "پاک اخطار":
            self.db.execute("UPDATE users SET warns=0 WHERE uid=?", (uid2,))
            return await self.say(
                f"✅ اخطارها پاک شدند\n{await self.member_label(uid2)} • بدون اخطار"
            )
        if cmd == "حذف":
            if not await self.remove(str(msg["reply_to_message_id"])):
                await self.say("❌ حذف پیام تأیید نشد.")
            return
        until = (
            0
            if cmd == "رفع سکوت"
            else int(time.time()) + minutes * 60
            if minutes
            else 2**62
        )
        self.db.execute("UPDATE users SET muted=? WHERE uid=?", (until, uid2))
        duration = f" • {minutes} دقیقه" if minutes else ""
        title = "🔇 سکوت فعال شد" if until else "🔊 سکوت برداشته شد"
        await self.say(f"{title}\n{await self.member_label(uid2)}{duration}")


ROOT = Path(__file__).resolve().parent


class Groups:
    def __init__(self, bot, bot_id, root):
        self.bot, self.bot_id = bot, bot_id
        self.root = Path(root)
        self.index = sqlite3.connect(
            self.root / "worldwar_groups.sqlite", isolation_level=None
        )
        self.index.executescript("""
        CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, chat TEXT UNIQUE, owner TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS public_handles(bot TEXT, uid TEXT, handle TEXT, saved INTEGER, PRIMARY KEY(bot,uid));
        CREATE TABLE IF NOT EXISTS progress(bot TEXT PRIMARY KEY, cursor TEXT);
        """)
        self.legacy = self.root / "manager.sqlite"
        self.original = None
        if self.legacy.exists():
            db = sqlite3.connect(self.legacy)
            try:
                row = db.execute("SELECT v FROM settings WHERE k='group'").fetchone()
                if row:
                    self.original = row[0]
            except sqlite3.OperationalError:
                pass
            finally:
                db.close()
        self.active = {}

    def open(self, group, msg, kind):
        if group in self.active:
            m = self.active.pop(group)
            self.active[group] = m
            return m, False
        uid = str(msg.get("sender_id") or "")
        first = False
        if (
            kind == "NewMessage"
            and uid
            and uid != self.bot_id
            and msg.get("sender_type") not in {"Bot", "Channel", "Group"}
            and not msg.get("is_edited")
            and not msg.get("forwarded_from")
            and normalize(msg.get("text") or "") in ACTIVATE
            and msg.get("message_id")
        ):
            first = (
                self.index.execute(
                    "INSERT OR IGNORE INTO groups(chat,owner) VALUES(?,?)", (group, uid)
                ).rowcount
                == 1
            )
        row = self.index.execute(
            "SELECT id,owner FROM groups WHERE chat=?", (group,)
        ).fetchone()
        if not row:
            return None, False
        if len(self.active) >= 80:
            self.active.pop(next(iter(self.active))).db.close()
        path = (
            self.legacy
            if group == self.original
            else self.root / f"worldwar_group_{row[0]}.sqlite"
        )
        m = Manager(self.bot, group, row[1], self.bot_id, path)
        m.directory=self.index
        self.active[group] = m
        return m, first

    async def sync_handle(self, chat, msg):
        uid = str(msg.get("sender_id") or "")
        if (
            not uid
            or uid == self.bot_id
            or msg.get("sender_type") in {"Bot", "Channel", "Group"}
            or msg.get("forwarded_from")
            or msg.get("is_edited")
        ):
            return
        try:
            info = (
                checked(await asyncio.wait_for(self.bot.get_chat(chat), timeout=5)).get(
                    "chat"
                )
                or {}
            )
        except Exception:
            info = {}
        handle = ""
        if (
            str(info.get("chat_type", "")).lower() == "user"
            and str(info.get("user_id") or uid) == uid
        ):
            handle = public_handle(info.get("user"), info)
        handle = handle or public_handle(msg.get("sender"), msg)
        if handle:
            self.index.execute(
                "INSERT OR REPLACE INTO public_handles VALUES(?,?,?,?)",
                (self.bot_id, uid, handle, int(time.time())),
            )
            answer = f"✅ آیدی {handle} دریافت شد. در گروه «پروفایلم» بفرست."
        else:
            self.index.execute(
                "DELETE FROM public_handles WHERE bot=? AND uid=?", (self.bot_id, uid)
            )
            answer = "روبیکا آیدی عمومی نفرستاد. در پروفایلت نام کاربری تنظیم کن و دوباره /profile بفرست."
        await self.bot.send_message(chat, answer)

    async def dispatch(self, item):
        group = item.get("chat_id") or ""
        msg = item.get("new_message") or {}
        if not group.startswith("g"):
            if (
                group.startswith("b")
                and item.get("type") == "NewMessage"
                and command(msg.get("text") or "") == "/profile"
            ):
                await self.sync_handle(group, msg)
            return
        m, first = self.open(group, msg, item.get("type"))
        if not m:
            if (
                (
                    guide(command(msg.get("text") or ""))
                    or command(msg.get("text") or "") == "نقش من"
                )
                and msg.get("sender_type") != "Bot"
                and str(msg.get("sender_id")) != self.bot_id
            ):
                await self.bot.send_message(
                    group,
                    "هنوز مالک تعیین نشده. اولین فرستندهٔ /start یا «فعال» مالک ربات این گروه می‌شود.\n\n"
                    + (guide(command(msg.get("text") or "")) or HELP),
                )
            return
        if first:
            await m.say(
                "👑 ربات فعال شد\nتو اولین نفر بودی و مالک ربات این گروه شدی.",
                str(msg["message_id"]),
            )
        await m.handle(item)

    async def batch(self, updates, started):
        # Keep each chat in delivery order while handling different groups concurrently.
        pending = {}
        for item in updates:
            chat = item.get("chat_id") or ""
            if chat.startswith("g") or (chat.startswith("b") and command((item.get("new_message") or {}).get("text") or "")=="/profile"):
                pending.setdefault(chat, []).append(item)

        async def process(items):
            # Handle a reply after its parent even if both arrive in reverse order.
            ordered = list(items)
            for item in items:
                msg = item.get("new_message") or {}
                reply = msg.get("reply_to_message_id")
                if not reply:
                    continue
                pos = ordered.index(item)
                for idx in range(pos + 1, len(ordered)):
                    parent = (ordered[idx].get("new_message") or {}).get("message_id")
                    if parent and str(parent) == str(reply):
                        ordered.insert(pos, ordered.pop(idx))
                        break
            for item in ordered:
                try:
                    msg = item.get("new_message") or {}
                    if not msg.get("time") or float(msg["time"]) >= started:
                        await self.dispatch(item)
                except Exception as error:
                    print("پردازش ناموفق", type(error).__name__, flush=True)

        queues = list(pending.values())
        for start in range(0, len(queues), 12):
            await asyncio.gather(*(process(q) for q in queues[start : start + 12]))

    def close(self):
        for m in self.active.values():
            m.db.close()
        self.index.close()


async def run():
    os.chdir(ROOT)
    token = TOKEN.strip()
    if not token:
        sys.exit("در خط اول فایل، توکن ربات را بین دو علامت نقل‌قول TOKEN بگذار.")
    print("در حال اتصال به روبیکا…", flush=True)
    logging.disable(logging.INFO)
    from rubka import Robot

    bot = Robot(token=token, parse_mode=None, timeout=20)
    # Rubka 8.1.14 otherwise creates a connector with ssl=False.
    bot._aiohttp_session = aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=20)
    )
    groups = None
    try:
        try:
            bot_id = checked(await bot.get_me())["bot"]["bot_id"]
        except Exception as error:
            sys.exit(
                f"اتصال اولیه ناموفق بود. توکن و اینترنت را بررسی کن. {type(error).__name__}"
            )
        groups = Groups(bot, bot_id, ROOT)
        print(NAME, "\nربات آماده است. در هر گروه /start یا «فعال» بفرست.", flush=True)
        row = groups.index.execute(
            "SELECT cursor FROM progress WHERE bot=?", (bot_id,)
        ).fetchone()
        offset = row[0] if row else None
        started = time.time() - 5
        while True:
            try:
                data = checked(await bot.get_updates(offset_id=offset, limit=50))
                await groups.batch(data.get("updates") or [], started)
                new = data.get("next_offset_id")
                if new and new != offset:
                    offset = new
                    groups.index.execute(
                        "INSERT OR REPLACE INTO progress VALUES(?,?)",
                        (bot_id, str(offset)),
                    )
                else:
                    await asyncio.sleep(1)
            except Exception as error:
                print("اتصال ناموفق، تلاش دوباره", type(error).__name__, flush=True)
                await asyncio.sleep(5)
    finally:
        if groups:
            groups.close()
        await bot.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
