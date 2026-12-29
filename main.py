# فقط این سه خط را پر کن. اگر در Railway تنظیم کرده‌ای، خالی بگذار.
TOKEN = "DBHBAH0EEOEMNAHFZFVFJBEJZPDRVSHJKXZEZIPTRZYQKNNVAOUVGKOXLGUKOAUZ"  # توکن ربات
ADMIN_PASSWORD = "admin12358791392ghjkef5"  # رمز پنل
ADMIN_ID = "u0K8dPT04425db5594e9be67c591e559"  # شناسه متنی حساب از دستور /myid
# --- END SETTINGS ---

import os

"""WORLD WAR MANAGER | Python 3.12
python -m pip install rubka==8.1.14 Pillow aiohttp
python world_war_manager.py
"""

import asyncio
import shutil
import secrets
import tempfile
import zipfile
from contextlib import closing
import logging
import re
import random
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path

import aiohttp

# Compatibility with existing Railway deployments.
def configured(key, value):
    return value.strip() or os.environ.get(key, "").strip()

BOT_TOKEN = configured("TOKEN", TOKEN)
PANEL_PASSWORD = configured("ADMIN_PASSWORD", ADMIN_PASSWORD)
OWNER_UID = configured("ADMIN_ID", ADMIN_ID)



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
TALK_HELP = """💬 سخنگو
پیام را با + شروع کن. مثلاً
+ سلام خوبی؟
+ حوصله‌ام سر رفته
+ یه جوک بگو
+ ساعت چنده؟
+ ۲۵ × ۴
+ بین چای و قهوه انتخاب کن
+ تاس بنداز
+ من کیم؟
سخنگو پاسخ‌های آماده دارد. «سخنگو خاموش» و «سخنگو روشن» مخصوص مدیران ربات است."""


def speech_key(text):
    text = normalize(unicodedata.normalize("NFKC", text)).casefold()
    text = re.sub(r"[ً-ٟ]", "", text)
    return " ".join(
        re.sub(r"([^\d\s])\1{2,}", r"\1", re.sub(r"[^\w\s]", " ", text)).split()
    )


TALK_RULES = [
    (
        "خداحافظ|خدافظ|فعلا|بای بای|bye",
        ["خداحافظ! امیدوارم زود برگردی 👋", "فعلاً فرمانده، مراقب خودت باش."],
    ),
    ("شب بخیر|شبت بخیر|شب خوش", ["شب آروم و خواب‌های قشنگ 🌙"]),
    ("صبح بخیر|صبح به خیر|صبحت بخیر", ["صبح تو هم بخیر ☀️ امروز چه برنامه‌ای داری؟"]),
    (
        "سلام|درود|hello|hi|hey|سلام علیکم|سلم",
        ["سلام! امروز چطوری؟", "درود فرمانده 👋 چه خبر؟", "سلام رفیق، خوش اومدی!"],
    ),
    (
        "خوبی|چطوری|حالت چطوره|چطوری خوبی|سلام خوبی|سلام چطوری",
        ["سلام! من آماده‌ام، خودت چطوری؟", "خوبم، مرسی که پرسیدی 🌱 تو خوبی؟"],
    ),
    ("خوبم|منم خوبم|عالی ام|عالیم", ["خوشحالم 😊 بهترین اتفاق امروزت چی بود؟"]),
    ("چه خبر|چخبر|چه خبرا|چه خبرها", ["خبر تازه رو تو بگو! امروز چه اتفاقی افتاده؟"]),
    (
        "مرسی|ممنون|دمت گرم|متشکرم|تشکر|خیلی ممنون",
        ["خواهش می‌کنم 🌷", "قابلی نداشت، رفیق!"],
    ),
    ("دوست دارم|دوستت دارم|عاشقتم|عزیزی", ["مرسی از محبتت 💛"]),
    (
        "اسمت چیه|کی هستی|تو کی هستی|تو کیی|خودتو معرفی کن|هوش مصنوعی هستی",
        [
            "من سخنگوی WORLD WAR هستم. با قواعد و جواب‌های آماده کار می‌کنم. برای دیدن مثال‌ها بگو «+ کمک»."
        ],
    ),
    (
        "چیکار میکنی|چه کار می کنی|داری چیکار می کنی",
        ["منتظرم یکی بگه «+ یه جوک بگو» 😄"],
    ),
    (
        "ناراحتم|حالم بده|خوب نیستم|دلم گرفته|غمگینم|تنها هستم",
        [
            "متأسفم که روز سختی داشتی. اگه دوست داری با یکی از آدم‌های مورد اعتمادت حرف بزن."
        ],
    ),
    ("خسته ام|خستم|خسته شدم", ["یه کم استراحت کن، یه لیوان آب هم می‌چسبه 🌱"]),
    ("گرسنه ام|گرسنمه|چی بخورم", ["املت، ساندویچ یا یه کاسه سوپ؟"]),
    ("خوابم میاد|خوابم می اد", ["وقتشه گوشی رو کنار بذاری و یکم استراحت کنی 🌙"]),
    (
        "حوصلم سر رفته|حوصله ام سر رفته|پیشنهاد بده|چی بازی کنیم",
        [
            "یکی سه تا ایموجی بفرسته و بقیه اسم فیلم رو حدس بزنن!",
            "هر نفر با آخرین حرف شهر قبلی یک شهر بگه. من شروع می‌کنم، شیراز!",
        ],
    ),
    (
        "جوک|جوک بگو|یه جوک بگو|بخندونم",
        [
            "به ساعت گفتم چرا عقب موندی؟ گفت منم یه کم زمان لازم دارم!",
            "به کامپیوترم گفتم استراحت کن. رفت روی حالت خواب و دیگه جوابمو نداد!",
            "کتاب ریاضی چرا ناراحت بود؟ چون کلی مسئله داشت!",
        ],
    ),
    (
        "معما|معما بگو|یه معما بگو|چیستان|چیستان بگو",
        ["چی هرچی ازش برداری بزرگ‌تر می‌شه؟ برای جواب بگو «+ جواب معما»."],
    ),
    ("جواب معما|چاله|گودال", ["جواب معمای من چاله است!"]),
    (
        "انگیزه بده|انگیزشی|جمله انگیزشی",
        ["کوچک‌ترین کاری که همین الان می‌تونی برای هدفت انجام بدی چیه؟ از همون شروع کن."],
    ),
    (
        "شعر|شعر بگو|یه شعر بگو",
        ["بنی‌آدم اعضای یکدیگرند\nکه در آفرینش ز یک گوهرند\n— سعدی"],
    ),
    (
        "سنگ کاغذ قیچی|سنگ|کاغذ|قیچی",
        ["انتخاب من سنگه 🪨", "من کاغذ رو انتخاب کردم 📄", "قیچی ✂️"],
    ),
    ("سکه|شیر یا خط|شیر خط", ["شیر 🪙", "خط 🪙"]),
]
REPLIES = {
    speech_key(k): answers
    for patterns, answers in TALK_RULES
    for k in patterns.split("|")
}


def talk_reply(text, learned, who, again):
    raw = normalize(text)
    key = speech_key(raw)
    if not raw or key in {"کمک", "راهنما", "چی بلدی", "چه کارهایی بلدی"}:
        return TALK_HELP
    if key in learned:
        return learned[key]
    if key in {"دوباره", "یکی دیگه", "یکی دیگه بگو"} and again:
        return talk_reply(again, learned, who, None)
    if key in {"من کیم", "اسمم چیه", "من کی هستم"}:
        return "تو " + who + " هستی."
    if key in {
        "ساعت",
        "ساعت چنده",
        "ساعت چند است",
        "الان ساعت چنده",
        "تاریخ",
        "امروز چندمه",
        "امروز چه روزیه",
    }:
        t = time.gmtime(time.time() + 12600)
        return (
            ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][
                t.tm_wday
            ]
            + " • "
            + time.strftime("%Y/%m/%d  |  %H:%M", t)
            + " به وقت تهران (میلادی)"
        )
    if key in {"تاس", "تاس بنداز", "عدد شانسی"}:
        return f"🎲 {random.randint(1, 6)}"
    m = re.fullmatch(r"(?:بین )?(.{1,40}?) (?:یا|و) (.{1,40}?) انتخاب کن[؟?]?", raw)
    if m:
        return "انتخاب من • " + random.choice(m.groups())
    m = re.fullmatch(r"(.{1,40}?) یا (.{1,40}?)[؟?]?", raw)
    if m:
        return random.choice(m.groups())
    m = re.fullmatch(
        r"([+-]?\d{1,12})\s*([+*/×÷-])\s*([+-]?\d{1,12})(?:\s*(?:چنده|میشه|چند میشه|=))?[؟?]?",
        raw,
    )
    if m:
        a, b = int(m[1]), int(m[3])
        if m[2] in "÷/":
            return f"{a / b:.10g}" if b else "تقسیم بر صفر تعریف نشده."
        return str({"+": a + b, "-": a - b, "*": a * b, "×": a * b}[m[2]])
    for q in (key, re.sub(r"^(?:سلام|ربات|داداش|رفیق|لطفا) +", "", key)):
        if q in REPLIES:
            return random.choice(REPLIES[q])
    if re.search(r"\b(اخطار|سکوت|بن|مدیر|ادمین|پروفایل|نظرسنجی|کوییز|فونت)\b", key):
        topic = next(
            (x for x in ("پروفایل", "نظرسنجی", "کوییز", "فونت", "ادمین") if x in key),
            "مدیریت",
        )
        return "برای آموزش این بخش بنویس «راهنما " + topic + "»."
    if re.search(r"\b(هوا|آب و هوا|قیمت|دلار|نتیجه بازی)\b", key):
        return "به اطلاعات لحظه‌ای دسترسی ندارم."
    if re.search(r"\b(ناراحتم|دلم گرفته|حالم بده|خوب نیستم)\b", key):
        return random.choice(REPLIES["ناراحتم"])
    if "جوک" in key.split() and "نگو" not in key:
        return random.choice(REPLIES["جوک"])
    for phrase in sorted(REPLIES, key=len, reverse=True):
        if len(phrase) >= 4 and f" {phrase} " in f" {key} ":
            return random.choice(REPLIES[phrase])
    return "این جمله رو هنوز بلد نیستم. برای چند مثال بنویس «+ کمک»."


PANEL = """👑 پنل خصوصی سازنده
وضعیت  •  گروه ها  •  کاربران
صفحه بعد ← کاربران ۲ یا گروه ها ۲
دانلود بکاپ ← لینک خصوصی ZIP
بکاپ ← همه دیتابیس‌ها و سورس بدون رمز و توکن
بازیابی  •  بازگشت بکاپ  •  بازیابی ریلی
پیام همگانی  •  لغو  •  گزارش همگانی
خاموش  •  روشن  ← همه گروه‌ها
سخنگو خاموش  •  سخنگو روشن
آموزش رنگ محبوبت چیه | آبی
فراموش رنگ محبوبت چیه
خروج  •  اعتبار ورود ۱۵ دقیقه"""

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
💬 راهنما سخنگو
⚙️ راهنما نصب"""
)

GUIDES = {
    "سخنگو": TALK_HELP,
    "پروفایل": """👤 پروفایل و آمار
پروفایلم یا /profile ← نام، آیدی، لقب، رتبه و فعالیت
آمارم ← آمار شخصی کوتاه
آمار گروه یا /stats ← پیام‌ها، فعالیت و سه عضو برتر
تنظیم لقب فرمانده  •  حذف لقب  •  اخطارهای من
شناسه یا /id ← شناسه خودت یا صاحب پیام ریپلای‌شده

اگر آیدی عمومی نمایش داده نشد، در خصوصی ربات /profile بفرست و دوباره در گروه «پروفایلم» را امتحان کن. نام و آیدی عمومی قابل دریافت در خصوصی برای پروفایل همین حساب در گروه‌ها استفاده می‌شوند.""",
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
                    value = raw.strip().removeprefix("@")
                    if re.fullmatch(
                        r"[a-zA-Z0-9_]{1,64}", value
                    ) and value.lower() not in {"none", "null"}:
                        return "@" + value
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
        self.directory = None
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
            self.db.execute(
                "INSERT OR IGNORE INTO blocked(uid) SELECT DISTINCT uid FROM ban_notices"
            )
            self.set("blocked_imported", "1")
        if "sent_at" not in {
            r[1] for r in self.db.execute("PRAGMA table_info(messages)")
        }:
            self.db.execute("ALTER TABLE messages ADD COLUMN sent_at INTEGER")
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS message_time ON messages(sent_at,uid)"
        )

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
            if not isinstance(info, dict):
                continue
            for key in ("username", "user_name", "sender_username"):
                raw = info.get(key)
                if not isinstance(raw, str):
                    continue
                handle = raw.strip().removeprefix("@")
                if re.fullmatch(
                    r"[a-zA-Z0-9_]{1,64}", handle
                ) and handle.lower() not in {"none", "null"}:
                    self.db.execute(
                        "INSERT OR REPLACE INTO handles(uid,handle) VALUES(?,?)",
                        (uid, "@" + handle),
                    )
                    return
                if raw == "":
                    self.db.execute("DELETE FROM handles WHERE uid=?", (uid,))
                    return

    def public_id(self, uid):
        row = self.db.execute(
            "SELECT handle FROM handles WHERE uid=?", (uid,)
        ).fetchone()
        return row[0] if row else ""

    def fallback_id(self, uid):
        return self.public_id(uid) or f"عضو شماره {self.number(uid)}"

    @staticmethod
    def sent_at(msg):
        now = int(time.time())
        try:
            stamp = int(msg.get("time") or now)
            if stamp > 10**12:
                stamp //= 1000
            return stamp if 0 < stamp <= now else now
        except (ValueError, TypeError, OverflowError):
            return now

    def label(self, uid, default="عضو گروه"):
        row = self.db.execute(
            "SELECT name,nickname FROM profiles WHERE uid=?", (uid,)
        ).fetchone()
        values = [
            v for v in row or () if v and uid not in v and not violation({"text": v})
        ]
        if row and not row[0] and self.public_id(uid):
            values.insert(0, self.public_id(uid))
        return " · ".join(dict.fromkeys(values)) or default

    async def ensure_name(self, uid):
        display, handle = self.synced(uid)
        if handle:
            self.record_handle(uid, {"username": handle})
        if display:
            self.db.execute(
                "INSERT INTO profiles(uid,name) VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET name=excluded.name",
                (uid, display),
            )
            return
        row = self.db.execute(
            "SELECT name FROM profiles WHERE uid=?", (uid,)
        ).fetchone()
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
                    if str(info.get("chat_type", "")).lower() in {
                        "group",
                        "channel",
                        "bot",
                    }:
                        continue
                    user = info.get("user") or info
                    self.record_handle(uid, user, info)
                    name = (
                        name
                        or self.display_name(info.get("user"))
                        or self.display_name(info)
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
            uid
            for uid in ids
            if not self.db.execute(
                "SELECT 1 FROM profiles WHERE uid=? AND name<>''", (uid,)
            ).fetchone()
        ]
        if missing:
            retries = getattr(self, "_name_retry", {})
            missing.sort(key=lambda uid: retries.get(uid, 0))
            await asyncio.gather(*(self.ensure_name(uid) for uid in missing[:6]))

        def entry(uid):
            label = self.label(uid, "")[: max(38, len(self.public_id(uid)))] or "عضو"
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
                (now - seconds, now),
            ).fetchone()

        day, week = window(86400), window(604800)
        admins, muted, warns = self.db.execute(
            """SELECT COUNT(CASE WHEN admin=1 AND uid<>? THEN 1 END),
                      COUNT(CASE WHEN muted>? THEN 1 END), COALESCE(SUM(warns),0)
               FROM users""",
            (self.owner, now),
        ).fetchone()
        leaders = self.db.execute(
            "SELECT uid,COUNT(*) AS n FROM messages GROUP BY uid ORDER BY n DESC,MIN(rowid) LIMIT 3"
        ).fetchall()
        await asyncio.gather(*(self.ensure_name(row["uid"]) for row in leaders))
        podium = "\n".join(
            f"{medal} {self.label(row['uid'], self.fallback_id(row['uid']))}  •  {row['n']:,} پیام"
            for medal, row in zip(("🥇", "🥈", "🥉"), leaders)
        )
        note = (
            f"\n{legacy:,} پیام بدون تاریخ فقط در آمار کل حساب شده‌اند."
            if legacy
            else ""
        )
        await self.say(
            "📊 آمار گروه\n\n"
            f"💬 کل پیام‌ها • {total:,}\n"
            f"👥 فرستندگان متمایز • {authors:,}\n"
            f"🕒 ۲۴ ساعت اخیر • {day[0]:,} پیام از {day[1]:,} نفر\n"
            f"📅 ۷ روز اخیر • {week[0]:,} پیام از {week[1]:,} نفر\n\n"
            f"🏆 فعال‌ترین اعضا از ابتدا\n{podium}\n\n"
            f"🛡 مدیران ربات با مالک • {admins + 1:,}\n"
            f"🔇 اعضای در سکوت • {muted:,}\n"
            f"⚠️ مجموع اخطارهای فعلی • {warns:,}\n"
            f"🚫 پیام‌های دارای لینک یا آیدی ثبت‌شده • {flagged:,}\n\n"
            "فقط پیام‌های ثبت‌شدهٔ همین گروه، شامل دستورها و پیام‌های حذف‌شده." + note,
            mid,
        )

    def synced(self, uid):
        if self.directory is None:
            return ("", "")
        row = self.directory.execute(
            "SELECT display,handle FROM directory WHERE bot=? AND uid=? AND saved>?",
            (self.bot_id, uid, int(time.time()) - 86400),
        ).fetchone()
        return row or ("", "")

    async def profile_handle(self, uid, msg):
        private_name, private_handle = self.synced(uid)
        name = (
            self.display_name(msg.get("sender"))
            or self.display_name(msg)
            or private_name
        )
        handle = public_handle(msg.get("sender"), msg) or private_handle
        if not handle or not name:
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
                    user = info.get("user") or {}
                    if user.get("user_id") and str(user["user_id"]) != uid:
                        continue
                    handle = handle or public_handle(user, info)
                    name = name or self.display_name(user) or self.display_name(info)
                    if handle and name:
                        break
                except Exception:
                    continue
        if name and name != uid:
            self.db.execute("UPDATE profiles SET name=? WHERE uid=?", (name, uid))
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
        name = self.db.execute(
            "SELECT name FROM profiles WHERE uid=?", (uid,)
        ).fetchone()[0]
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
            f"👤 نام • {name or nickname or 'روبیکا نام را نفرستاد'}",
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
        if not handle or not name:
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
        self.db.execute("INSERT OR IGNORE INTO blocked(uid) VALUES(?)", (uid,))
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

    def global_option(self, key, default):
        if self.directory is None:
            return default
        row = self.directory.execute(
            "SELECT value FROM panel WHERE bot=? AND key=?", (self.bot_id, key)
        ).fetchone()
        return row[0] if row else default

    async def talk(self, uid, mid, text):
        if (
            self.global_option("talk", "روشن") == "خاموش"
            or self.get("speaker", "1") == "0"
        ):
            return
        if len(text) > 400:
            return await self.say("جمله کوتاه‌تر از ۴۰۰ نویسه بفرست.", mid)
        if not hasattr(self, "conversation"):
            self.conversation = {}
        now = time.monotonic()
        last, previous = self.conversation.get(uid, (0, ""))
        if now - last < 1.5 and last:
            return
        if len(self.conversation) > 512:
            self.conversation.clear()
        if now - last > 600:
            previous = ""
        key = speech_key(text)
        repeat = key in {"دوباره", "یکی دیگه", "یکی دیگه بگو"}
        self.conversation[uid] = (now, previous if repeat else text)
        key = speech_key(previous) if repeat and previous else key
        answer = self.global_option("reply:" + key, "")
        reply = talk_reply(
            text,
            {key: answer} if answer else {},
            self.label(uid, self.public_id(uid) or "عضو این گروه"),
            previous,
        )
        return await self.say(reply, mid)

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
                and (guide(cmd) or cmd == "نقش من")
                and self.admin(str(msg.get("sender_id") or ""))
            ):
                return await self.say(
                    "⏸ ربات غیرفعال است. برای شروع دوباره /start بفرست.\n\n"
                    + (guide(cmd) or HELP)
                )
            if not (direct and cmd in ACTIVATE and msg.get("message_id")):
                return
            sender = str(msg.get("sender_id") or "")
            if not sender or sender == self.bot_id or not self.admin(sender):
                return
            mid = str(msg["message_id"])
            if not self.db.execute(
                "INSERT OR IGNORE INTO messages(mid,uid,sent_at) VALUES(?,?,?)",
                (mid, sender, self.sent_at(msg)),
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
            "INSERT OR IGNORE INTO messages(mid,uid,sent_at) VALUES(?,?,?)",
            (mid, uid, self.sent_at(msg)),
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
        if direct and text.startswith(("+", "＋")):
            return await self.talk(uid, mid, text[1:].strip())
        if direct and self.admin(uid):
            if cmd in {"سخنگو روشن", "سخنگو خاموش"}:
                self.set("speaker", "1" if cmd.endswith("روشن") else "0")
                return await self.say("✅ " + cmd + " در این گروه", mid)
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
                "🛡 مدیر جدید\n"
                + await self.member_label(uid2)
                + " به تیم مدیریت اضافه شد."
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


CODE = Path(__file__).resolve().parent
def storage_root():
    mount = os.getenv("RAILWAY_VOLUME_MOUNT_PATH")
    path = Path(mount or "/data").resolve()
    if path.is_dir() and os.access(path, os.W_OK):
        if not mount:
            print("No Railway Volume detected. Data may be temporary.", flush=True)
        return path
    if mount:
        raise RuntimeError("Configured Railway volume unavailable. Check mount: " + mount)
    print("WARNING: No Railway Volume. Temporary data may be lost on redeploy.", flush=True)
    return CODE if os.access(CODE, os.W_OK) else Path(tempfile.mkdtemp(prefix="worldwar-"))


ROOT = storage_root()


def backup_error(exc):
    if isinstance(exc, RubikaFailure) and re.fullmatch(
        r"[A-Z0-9_]{2,36}", str(exc.status)
    ):
        return str(exc.status)
    if isinstance(exc, OSError) and exc.errno:
        return f"{type(exc).__name__}-{exc.errno}"
    return type(exc).__name__


MAX_ZIP = 50 * 1024 * 1024
MAX_DATA = 256 * 1024 * 1024
INDEX_TABLES = ("groups", "public_handles", "directory", "panel", "progress")
CHAT_TABLES = (
    "settings",
    "users",
    "messages",
    "profiles",
    "handles",
    "blocked",
    "ban_notices",
    "warnings_sent",
    "polls",
)


async def download_backup(bot, file_id, path):
    url = await bot.get_url_file(file_id)
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("download")
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=120)
    ) as client:
        async with client.get(url, allow_redirects=False) as response:
            if response.status != 200 or (response.content_length or 0) > MAX_ZIP:
                raise ValueError("size or response")
            with path.open("xb") as out:
                async for chunk in response.content.iter_chunked(65536):
                    if out.tell() + len(chunk) > MAX_ZIP:
                        raise ValueError("size")
                    out.write(chunk)


def import_db(z, filename, dest, tables):
    # Read only schema-known data into a fresh local schema. Never execute archive SQL.
    incoming = (
        Path(dest.execute("PRAGMA database_list").fetchone()[2]).parent / "incoming.db"
    )
    with z.open(filename) as src, incoming.open("xb") as out:
        shutil.copyfileobj(src, out, length=65536)
    try:
        with closing(
            sqlite3.connect(incoming.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as source:
            source.execute("PRAGMA trusted_schema=OFF")
            source.execute("PRAGMA query_only=ON")
            if hasattr(source, "setlimit"):
                source.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2 * 1024 * 1024)
            names = set()
            for typ, name, sql in source.execute(
                "SELECT type,name,sql FROM sqlite_master"
            ):
                if typ == "index":
                    continue
                if (
                    typ != "table"
                    or name not in (*tables, "sqlite_sequence")
                    or "VIRTUAL" in (sql or "").upper()
                ):
                    raise ValueError("schema")
                names.add(name)
            if (
                set(tables) - names
                or source.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            ):
                raise ValueError("integrity")
            dest.execute("BEGIN")
            try:
                for table in tables:
                    cols = [r[1] for r in dest.execute(f"PRAGMA table_info({table})")]
                    if set(cols) != {
                        r[1] for r in source.execute(f"PRAGMA table_info({table})")
                    }:
                        raise ValueError("columns")
                    if table == "progress":
                        continue
                    dest.execute(f"DELETE FROM {table}")
                    fields = ",".join(cols)
                    marks = ",".join("?" for _ in cols)
                    dest.executemany(
                        f"INSERT INTO {table}({fields}) VALUES({marks})",
                        source.execute(f"SELECT {fields} FROM {table} ORDER BY rowid"),
                    )
                dest.commit()
            except Exception:
                dest.rollback()
                raise
            if dest.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("copy")
    finally:
        incoming.unlink(missing_ok=True)


def prepare_restore(path, staging, bot_id):
    if path.stat().st_size > MAX_ZIP:
        raise ValueError("size")
    total = 0
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if (
            len(names) != len(z.infolist())
            or len(names) > 5000
            or sum(i.file_size for i in z.infolist()) > MAX_DATA
        ):
            raise ValueError("limits")
        for entry in z.infolist():
            if entry.flag_bits & 1 or not re.fullmatch(
                r"(?:worldwar_groups|manager|worldwar_group_[1-9][0-9]*)\.sqlite|world_war_manager\.py|requirements\.txt|restore\.txt",
                entry.filename,
            ):
                raise ValueError("unexpected entry")
        with closing(Groups(None, bot_id, staging)) as clean:
            import_db(z, "worldwar_groups.sqlite", clean.index, INDEX_TABLES)
            groups = dict(clean.index.execute("SELECT chat,id FROM groups"))
            if any(
                not re.fullmatch(r"g[a-zA-Z0-9_-]{1,128}", g) or n < 1
                for g, n in groups.items()
            ):
                raise ValueError("group list")
            seen = set()
            for file in sorted(names):
                if not file.endswith(".sqlite") or file == "worldwar_groups.sqlite":
                    continue
                with closing(
                    Manager(None, "temporary", "", bot_id, staging / file).db
                ) as dest:
                    import_db(z, file, dest, CHAT_TABLES)
                    group = dest.execute(
                        "SELECT v FROM settings WHERE k='group'"
                    ).fetchone()[0]
                    if (
                        group not in groups
                        or group in seen
                        or file
                        not in (
                            "manager.sqlite",
                            f"worldwar_group_{groups[group]}.sqlite",
                        )
                    ):
                        raise ValueError("wrong group")
                    seen.add(group)
                    total += dest.execute("SELECT count(*) FROM messages").fetchone()[0]
            if seen != set(groups):
                raise ValueError("missing group files")
    return len(groups), total


class Groups:
    def __init__(self, bot, bot_id, root):
        self.bot, self.bot_id = bot, bot_id
        self.base = Path(root).resolve()
        self.root = self.base
        marker = self.base / "worldwar-current.txt"
        if marker.exists():
            name = marker.read_text(encoding="ascii").strip()
            if (
                not re.fullmatch(r"ww-state-[0-9a-f]{24}", name)
                or (self.base / name).is_symlink()
                or not (self.base / name / "worldwar_groups.sqlite").is_file()
            ):
                raise RuntimeError("مسیر داده‌های بازیابی‌شده پیدا نشد")
            self.root = self.base / name
        self.index = sqlite3.connect(
            self.root / "worldwar_groups.sqlite", isolation_level=None
        )
        self.index.executescript("""
        CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, chat TEXT UNIQUE, owner TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS public_handles(bot TEXT, uid TEXT, handle TEXT, saved INTEGER, PRIMARY KEY(bot,uid));
        CREATE TABLE IF NOT EXISTS directory(bot TEXT,uid TEXT,display TEXT,handle TEXT,saved INTEGER,PRIMARY KEY(bot,uid));
        CREATE TABLE IF NOT EXISTS panel(bot TEXT,key TEXT,value TEXT,PRIMARY KEY(bot,key));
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
        self.draft = None
        self.stop_broadcast = False
        self.mailing = None
        self.download = None
        self.auth = {}
        self.password_request = (None, 0)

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
        m.directory = self.index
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
        if str(info.get("chat_type", "User")).lower() != "user":
            info = {}
        user = info.get("user") or {}
        handle = public_handle(user, info, msg.get("sender"), msg)
        name = (
            Manager.display_name(user)
            or Manager.display_name(info)
            or Manager.display_name(msg.get("sender"))
            or Manager.display_name(msg)
        )
        if name or handle:
            # Rubika can distinguish the private sender id from the User chat's user_id.
            public_uid = str(info.get("user_id") or uid)
            if public_uid != uid and str(info.get("chat_id") or chat) == chat:
                self.index.execute(
                    "INSERT OR REPLACE INTO directory VALUES(?,?,?,?,?)",
                    (self.bot_id, public_uid, name, handle, int(time.time())),
                )
            self.index.execute(
                "INSERT OR REPLACE INTO directory VALUES(?,?,?,?,?)",
                (self.bot_id, uid, name, handle, int(time.time())),
            )
            self.index.execute(
                "INSERT OR REPLACE INTO public_handles VALUES(?,?,?,?)",
                (self.bot_id, uid, handle, int(time.time())),
            )
            answer = f"👤 نام • {name or 'دریافت نشد'}\n🆔 آیدی • {handle or 'دریافت نشد'}\nدر گروه «پروفایلم» بفرست."
        else:
            answer = "روبیکا اطلاعات عمومی این حساب را نفرستاد. در پروفایل روبیکا نام کاربری تنظیم کن و دوباره /profile بفرست."
        await self.bot.send_message(chat, answer)

    def setting(self, key, default=""):
        row = self.index.execute(
            "SELECT value FROM panel WHERE bot=? AND key=?", (self.bot_id, key)
        ).fetchone()
        return row[0] if row else default

    def change(self, key, value):
        self.index.execute(
            "INSERT OR REPLACE INTO panel VALUES(?,?,?)", (self.bot_id, key, value)
        )

    def paths(self):
        for number, chat, owner in self.index.execute(
            "SELECT id,chat,owner FROM groups ORDER BY id"
        ):
            path = (
                self.legacy
                if chat == self.original
                else self.root / f"worldwar_group_{number}.sqlite"
            )
            yield number, chat, owner, path

    def report(self, section, page):
        users = {}
        groups = []
        total = 0
        for num, chat, owner, path in self.paths():
            if not path.is_file():
                groups.append(f"#{num} • داده پیدا نشد")
                continue
            with closing(sqlite3.connect(path)) as db:
                settings = dict(db.execute("SELECT k,v FROM settings"))
                count = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
                total += count
                records = db.execute("""SELECT m.uid, m.n, p.name, h.handle FROM
                (SELECT uid,COUNT(*) n FROM messages GROUP BY uid) m
                LEFT JOIN profiles p ON p.uid=m.uid LEFT JOIN handles h ON h.uid=m.uid""").fetchall()
                for uid, n, name, handle in records:
                    entry = users.setdefault(uid, [0, 0, ""])
                    entry[0] += n
                    entry[1] += 1
                    entry[2] = handle or entry[2] or name or ""
                state = (
                    "غیرفعال"
                    if settings.get("enabled") == "0"
                    else "بسته"
                    if settings.get("locked") == "1"
                    else "باز"
                )
                groups.append(
                    f"#{num} • {settings.get('group_title') or chat} • {state}\n{len(records)} فرستنده، {count} پیام\n{chat}"
                )
        if section == "وضعیت":
            return f"📊 وضعیت کل\nربات • {self.setting('power', 'روشن')}\nگروه‌های ثبت‌شده • {len(groups)}\nفرستندگان یکتا • {len(users)}\nپیام‌های ثبت‌شده • {total}\nسخنگو • {self.setting('talk', 'روشن')}"
        rows = (
            groups
            if section == "گروه ها"
            else [
                f"{(label or 'کاربر')[:60]} • {n} پیام در {k} گروه\n{uid}"
                for uid, (n, k, label) in sorted(users.items(), key=lambda x: -x[1][0])
            ]
        )
        pages = max(1, (len(rows) + 11) // 12)
        if not 1 <= page <= pages:
            return f"صفحه‌ای از ۱ تا {pages} انتخاب کن."
        return (
            f"{section}  •  {len(rows)}  ┃  صفحه {page} از {pages}\n\n"
            + ("\n\n".join(rows[12 * (page - 1) : 12 * page]) or "هنوز موردی ثبت نشده.")
            + (f"\n\nادامه ← {section} {page + 1}" if page < pages else "")
        )

    def revoke_download(self):
        if self.download:
            _, _, handle, timer = self.download
            self.download = None
            timer.cancel()
            handle.close()

    def download_link(self, path):
        domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", domain):
            return "در Railway بخش Networking گزینه Generate Domain را بزن و دوباره «دانلود بکاپ» بفرست."
        token = secrets.token_urlsafe(32)
        self.revoke_download()
        self.download = (
            token,
            time.monotonic() + 300,
            path.open("rb"),
            asyncio.get_running_loop().call_later(300, self.revoke_download),
        )
        return (
            "🔐 لینک خصوصی و یک‌بارمصرف • ۵ دقیقه اعتبار\n"
            "در مرورگر باز کن و دکمه دانلود را بزن. لینک را به کسی نده.\n"
            f"https://{domain}/backup#{token}"
        )

    def fresh_download(self):
        try:
            with tempfile.TemporaryDirectory(dir=self.base) as tmp:
                path = self.archive(tmp)
                with zipfile.ZipFile(path) as z:
                    if z.testzip() is not None:
                        raise zipfile.BadZipFile()
                # Linux keeps the open file readable after removing its temporary name.
                return self.download_link(path)
        except Exception as exc:
            return (
                f"ساخت بکاپ ناموفق بود ({backup_error(exc)}). فضای Volume را بررسی کن."
            )

    def download_app(self):
        from aiohttp import web

        headers = {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        }

        async def home(request):
            return web.Response(text="OK")

        async def page(request):
            return web.Response(
                headers=headers,
                content_type="text/html",
                text="""<!doctype html>
<html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>World War Manager</title><h2>دانلود بکاپ خصوصی</h2>
<form method="post" action="/backup"><input type="hidden" name="key" id="key">
<button id="save" disabled>دانلود فایل ZIP</button></form>
<p id="info">لینک کامل را از پیوی ربات در مرورگر باز کن.</p>
<script>
const key=location.hash.slice(1);
if (/^[A-Za-z0-9_-]{43}$/.test(key)){
document.getElementById('key').value=key;
document.getElementById('save').disabled=false;
document.getElementById('info').textContent='این لینک فقط یک بار کار می‌کند.';
history.replaceState(null,'','/backup');
}
</script></html>""",
            )

        async def fetch(request):
            if request.content_type != "application/x-www-form-urlencoded":
                raise web.HTTPBadRequest()
            token = (await request.post()).get("key", "")
            current = self.download
            if (
                not current
                or time.monotonic() >= current[1]
                or not token.isascii()
                or not secrets.compare_digest(token, current[0])
            ):
                return web.Response(
                    status=410,
                    headers=headers,
                    text="لینک معتبر نیست. در پیوی ربات دوباره «دانلود بکاپ» بفرست.",
                )
            self.download = None
            current[3].cancel()
            with current[2] as f:
                out = web.StreamResponse(
                    headers={
                        **headers,
                        "Content-Type": "application/zip",
                        "Content-Disposition": 'attachment; filename="WorldWar-backup.zip"',
                        "Content-Length": str(os.fstat(f.fileno()).st_size),
                    }
                )
                await out.prepare(request)
                while chunk := f.read(65536):
                    await out.write(chunk)
                await out.write_eof()
                return out

        app = web.Application(client_max_size=1024)
        app.router.add_get("/", home)
        app.router.add_get("/backup", page)
        app.router.add_post("/backup", fetch)
        return app

    def archive(self, folder):
        folder = Path(folder)
        target = folder / "WorldWar-backup.zip"
        files = [self.root / "worldwar_groups.sqlite"] + [
            path for _, _, _, path in self.paths()
        ]
        if self.legacy.exists() and self.legacy not in files:
            files.append(self.legacy)
        with zipfile.ZipFile(
            target, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False
        ) as z:
            for src in files:
                if not src.is_file():
                    raise FileNotFoundError(src.name)
                dest = folder / src.name
                with (
                    closing(sqlite3.connect(src)) as source,
                    closing(sqlite3.connect(dest)) as snap,
                ):
                    source.backup(snap)
                    if snap.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise sqlite3.DatabaseError("Snapshot integrity check failed")
                z.write(dest, dest.name)
            code = Path(__file__).read_text(encoding="utf-8")

            # Exclude the whole private section, including multiline values.
            _, marker, body = code.partition("\n# --- END SETTINGS ---\n")
            if not marker:
                raise ValueError("Missing settings boundary")
            clean = "".join(f'{key} = ""\n' for key in ("TOKEN", "ADMIN_PASSWORD", "ADMIN_ID"))
            z.writestr("world_war_manager.py", clean + marker + body)
            z.writestr(
                "requirements.txt",
                "rubka==8.1.14\naiohttp>=3.10,<4\nPillow>=11,<14\ncryptography>=43\n",
            )
            z.writestr(
                "restore.txt",
                "در پیوی ربات به /admin وارد شو، بازیابی بفرست، ZIP را به صورت فایل ارسال و بعد از بررسی خلاصه تأیید کن. برای نصب دستی، ربات را متوقف کن. فایل‌ها را در پوشه‌ای جدا استخراج کن. توکن، شناسه صاحب پنل و رمز دلخواه غیرخالی را در ابتدای فایل پایتون بگذار. سپس یک نسخه از ربات را اجرا کن. فایل‌های sqlite را کنار برنامه نگه دار.",
            )
        return target

    async def upload_zip(self, path):
        # Rubka's streaming uploader expects data.file_id. Some responses
        # put file_id at the top level. Use a sized multipart body as fallback.
        url = await self.bot.get_upload_url("File")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise RubikaFailure("NO_UPLOAD_URL")
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=120)
        ) as client:
            with path.open("rb") as stream:
                form = aiohttp.FormData()
                form.add_field(
                    "file", stream, filename=path.name, content_type="application/zip"
                )
                async with client.post(
                    url, data=form, allow_redirects=False
                ) as response:
                    if response.status != 200:
                        raise RubikaFailure(f"HTTP_{response.status}")
                    body = await response.json(content_type=None)
        if not isinstance(body, dict) or body.get("status", "OK") != "OK":
            raise RubikaFailure("UPLOAD_REJECTED")
        data = body.get("data")
        file_id = (data.get("file_id") if isinstance(data, dict) else None) or body.get(
            "file_id"
        )
        if not isinstance(file_id, str) or not file_id.strip():
            raise RubikaFailure("NO_FILE_ID")
        return file_id.strip()

    async def backup(self, chat):
        stage = "ساخت نسخه پشتیبان"
        caption = "بکاپ خصوصی شامل اطلاعات کاربران است. آن را منتشر نکن."
        try:
            with tempfile.TemporaryDirectory(
                dir=self.base, prefix=".ww-snapshot-"
            ) as folder:
                path = self.archive(folder)
                stage = "بررسی فایل ZIP"
                with zipfile.ZipFile(path) as archive:
                    if archive.testzip() is not None:
                        raise zipfile.BadZipFile()
                phase = "ارسال فایل"
                try:
                    if path.stat().st_size > 50 * 1024 * 1024:
                        raise RubikaFailure("FILE_TOO_LARGE")
                    try:
                        result = await asyncio.wait_for(
                            self.bot.send_document(chat, path=str(path), text=caption),
                            timeout=120,
                        )
                    except ValueError as exc:
                        if "file_id" not in str(exc):
                            raise
                        phase = "بارگذاری دوباره"
                        file_id = await asyncio.wait_for(
                            self.upload_zip(path), timeout=135
                        )
                        phase = "ارسال با شناسه فایل"
                        result = await asyncio.wait_for(
                            self.bot.send_document(chat, file_id=file_id, text=caption),
                            timeout=30,
                        )
                    checked(result)
                except Exception as exc:
                    code = backup_error(exc)
                    print(f"Backup: {phase} [{code}]", flush=True)
                    stage = "ذخیره نسخه محلی"
                    private = self.base / "private_backups"
                    private.mkdir(mode=0o700, exist_ok=True)
                    if private.is_symlink():
                        raise PermissionError()
                    path.chmod(0o600)
                    dest = private / "WorldWar-latest.zip"
                    os.replace(path, dest)
                    if os.getenv("RAILWAY_PUBLIC_DOMAIN"):
                        return (
                            "ارسال فایل تأیید نشد. از این لینک دانلود کن.\n"
                            + self.download_link(dest)
                        )
                    return (
                        f"⚠️ بکاپ ساخته شد. {phase} تأیید نشد ({code}).\n"
                        "آخرین نسخه سالم در پوشه ربات ذخیره شد.\nprivate_backups/WorldWar-latest.zip\n"
                        "این فایل خصوصی است. آن را از فایل‌منیجر دستگاه یا هاست دریافت کن."
                    )
        except Exception as exc:
            code = backup_error(exc)
            print(f"Backup: {stage} [{code}]", flush=True)
            advice = "فضای خالی و اجازه نوشتن در پوشه ربات را بررسی کن."
            if isinstance(exc, sqlite3.DatabaseError):
                advice = "بررسی دیتابیس ناموفق بود. فایل‌های sqlite را حذف نکن."
            elif isinstance(exc, FileNotFoundError):
                advice = "یکی از فایل‌های ربات یا دیتابیس گروه‌ها پیدا نشد."
            return f"⚠️ {stage} ناموفق بود ({code}).\n{advice}"

    def clear_draft(self):
        if self.draft:
            if "timer" in self.draft:
                self.draft["timer"].cancel()
            temp = self.draft.get("temp")
            if temp:
                temp.cleanup()
            self.draft = None

    def switch_state(self, draft):
        # Keep the existing generation intact and atomically change the active pointer.
        backups = self.base / "private_backups"
        backups.mkdir(mode=0o700, exist_ok=True)
        if backups.is_symlink():
            raise PermissionError()
        with tempfile.TemporaryDirectory(dir=self.base) as tmp:
            snapshot = self.archive(tmp)
            check = Path(tmp) / "check"
            check.mkdir(mode=0o700)
            prepare_restore(snapshot, check, self.bot_id)
            snapshot.chmod(0o600)
            os.replace(snapshot, backups / "before-restore.zip")
        name = "ww-state-" + secrets.token_hex(12)
        dest = self.base / name
        os.replace(draft["stage"], dest)
        replacement = Groups(self.bot, self.bot_id, dest)
        try:
            progress = self.index.execute("SELECT bot,cursor FROM progress").fetchall()
            replacement.index.executemany(
                "INSERT OR REPLACE INTO progress VALUES(?,?)", progress
            )
            marker = self.base / (name + ".tmp")
            marker.write_text(name, encoding="ascii")
            os.replace(marker, self.base / "worldwar-current.txt")
        except Exception:
            replacement.close()
            raise
        for manager in self.active.values():
            manager.db.close()
        self.active = {}
        self.index.close()
        self.root = dest
        self.index = replacement.index
        self.original = replacement.original
        self.legacy = replacement.legacy

    async def broadcast(self, chat, targets, text):
        ok = 0
        failed = []
        for i, (number, target) in enumerate(targets):
            if self.stop_broadcast or self.setting("power", "روشن") == "خاموش":
                break
            try:
                checked(
                    await asyncio.wait_for(
                        self.bot.send_message(target, text), timeout=30
                    )
                )
                ok += 1
            except Exception:
                failed.append(str(number))
            if i + 1 < len(targets):
                await asyncio.sleep(1)
        report = f"📣 گزارش همگانی\nپذیرفته‌شده توسط روبیکا • {ok}\nتأییدنشده • {len(failed)}\nارسال‌نشده • {len(targets) - ok - len(failed)}"
        if failed:
            report += "\nشماره گروه‌های تأییدنشده • " + ", ".join(failed[:80])
        self.change("broadcast_report", report)
        try:
            await self.bot.send_message(chat, report)
        except Exception:
            print("Broadcast report saved", flush=True)

    async def actions(self, session, cmd, text, msg, send):
        chat = session[0]
        now = time.monotonic()
        if self.draft and self.draft["expires"] <= now:
            self.clear_draft()
        busy = self.mailing is not None and not self.mailing.done()
        if cmd == "گزارش همگانی":
            await send(
                "ارسال در حال انجام است."
                if busy
                else self.setting("broadcast_report", "هنوز گزارشی نیست.")
            )
            return True
        if cmd in {"لغو", "لغو ارسال", "لغو بازیابی"}:
            self.clear_draft()
            self.stop_broadcast = True
            await send(
                "ارسال به مقصدهای بعدی متوقف می‌شود." if busy else "درخواست لغو شد."
            )
            return True
        draft = self.draft if self.draft and self.draft["session"] == session else None
        file = msg.get("file") or {}
        match = re.fullmatch(
            r"(?:پیام همگانی|ارسال همگانی|همگانی|/broadcast)(?:\s+(.+))?", text, re.S
        )
        if (
            cmd
            in {"بازیابی", "بازیابی بکاپ", "/restore", "بازگشت بکاپ", "بازیابی ریلی"}
            or match
        ):
            if busy:
                await send("ابتدا پایان ارسال همگانی را صبر کن یا «لغو» بفرست.")
                return True
            self.clear_draft()
            draft = self.draft = {
                "session": session,
                "expires": now + 300,
                "kind": "message" if match else "zip",
            }
            if not match and cmd not in {"بازگشت بکاپ", "بازیابی ریلی"}:
                await send(
                    "📦 فایل ZIP بکاپ ربات را تا ۵ دقیقه دیگر همین‌جا به صورت فایل بفرست. فعلاً چیزی تغییر نمی‌کند. برای انصراف «لغو» بفرست."
                )
                return True
            if match:
                text = (match[1] or "").strip()
                if not text:
                    await send(
                        "متن پیام را همین‌جا بفرست. پیش از ارسال به همه گروه‌ها، پیش‌نمایش می‌بینی. برای انصراف «لغو» بفرست."
                    )
                    return True
        if not draft:
            if file or cmd.startswith(
                ("تایید ارسال", "تأیید ارسال", "تایید بازیابی", "تأیید بازیابی")
            ):
                await send(
                    "درخواست فعالی وجود ندارد. ابتدا «بازیابی» یا «پیام همگانی» بفرست."
                )
                return True
            return False
        if draft["kind"] == "zip":
            rollback = cmd == "بازگشت بکاپ"
            railway = cmd == "بازیابی ریلی"
            if railway and (
                not os.getenv("RESTORE_KEY") or not (CODE / "backup.enc").is_file()
            ):
                self.clear_draft()
                await send(
                    "وجود فایل backup.enc و متغیر RESTORE_KEY را در Railway بررسی کن."
                )
                return True
            if not railway and not rollback and not file.get("file_id"):
                await send("منتظر فایل ZIP هستم. برای انصراف «لغو» بفرست.")
                return True
            await send("🔎 در حال بررسی فایل و سلامت دیتابیس‌ها…")
            try:
                temp = draft["temp"] = tempfile.TemporaryDirectory(
                    dir=self.base, prefix=".ww-restore-"
                )
                folder = Path(temp.name)
                source = folder / "upload.zip"
                if railway:
                    from cryptography.fernet import Fernet

                    source.write_bytes(
                        Fernet(os.environ["RESTORE_KEY"].strip().encode()).decrypt(
                            (CODE / "backup.enc").read_bytes()
                        )
                    )
                elif rollback:
                    source = self.base / "private_backups" / "before-restore.zip"
                else:
                    await asyncio.wait_for(
                        download_backup(self.bot, file["file_id"], source), timeout=135
                    )
                stage = folder / "state"
                stage.mkdir(mode=0o700)
                n, total = prepare_restore(source, stage, self.bot_id)
            except Exception as e:
                self.clear_draft()
                await send(
                    f"بازیابی انجام نشد ({type(e).__name__}). فایل کامل و اصلی بکاپ را بفرست. داده فعلی تغییر نکرد."
                )
                return True
            draft.update(kind="بازیابی", stage=stage)
            preview = f"📦 بکاپ معتبر • {n} گروه و {total} پیام ثبت‌شده\nداده‌ها و تنظیمات فعلی همه گروه‌ها جایگزین می‌شوند. نسخهٔ قبلی با «بازگشت بکاپ» قابل برگشت است. کد، رمز و توکن عوض نمی‌شوند."
        elif draft["kind"] == "message":
            if (
                not text
                or file
                or len(text.encode("utf-16-le")) > 6000
                or any(
                    secret and secret in text
                    for secret in (
                        BOT_TOKEN,
                        PANEL_PASSWORD,
                        os.getenv("RESTORE_KEY"),
                    )
                )
            ):
                await send(
                    "پیام متنی تا ۳۰۰۰ واحد متنی و بدون رمز یا توکن بفرست یا بنویس «لغو»."
                )
                return True
            targets = tuple((n, c) for n, c, _, _ in self.paths() if c.startswith("g"))
            if not targets or self.setting("power", "روشن") == "خاموش":
                self.clear_draft()
                await send("ربات خاموش است یا گروهی ثبت نشده.")
                return True
            draft.update(kind="ارسال", targets=targets, text=text)
            preview = f"📣 پیش‌نمایش • همهٔ {len(targets)} گروه ثبت‌شده، شامل گروه‌های غیرفعال\n\n{text}\n\n────"
        else:
            confirm = cmd.replace("تأیید", "تایید").translate(
                str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
            )
            if confirm != draft["confirmation"]:
                await send("برای ادامه، عبارت تأیید آخرین پیش‌نمایش یا «لغو» را بفرست.")
                return True
            if draft["kind"] == "بازیابی":
                try:
                    self.switch_state(draft)
                except Exception as e:
                    await send(
                        f"بازیابی انجام نشد ({type(e).__name__}). دسترسی و فضای ذخیره‌سازی را بررسی کن."
                    )
                else:
                    await send(
                        "✅ داده‌ها بازیابی شدند. وضعیت را با «وضعیت» بررسی کن. برای برگشت بنویس «بازگشت بکاپ»."
                    )
                finally:
                    self.clear_draft()
            else:
                self.clear_draft()
                self.stop_broadcast = False
                self.mailing = asyncio.create_task(
                    self.broadcast(chat, draft["targets"], draft["text"])
                )
                await send("📣 ارسال شروع شد. برای توقف «لغو» بفرست.")
            return True
        draft["confirmation"] = (
            f"تایید {draft['kind']} {secrets.randbelow(900000) + 100000}"
        )
        draft["expires"] = time.monotonic() + 300
        draft["timer"] = asyncio.get_running_loop().call_later(300, self.clear_draft)
        await send(
            preview
            + "\n\nتا ۵ دقیقه همین عبارت را بفرست یا بنویس «لغو»\n"
            + draft["confirmation"]
        )
        return True

    async def private(self, chat, msg):
        uid = str(msg.get("sender_id") or "")
        if (
            not uid
            or uid == self.bot_id
            or msg.get("sender_type") in {"Bot", "Channel", "Group"}
            or msg.get("is_edited")
        ):
            return
        text = (msg.get("text") or "").strip()
        if msg.get("forwarded_from") or msg.get("file"):
            session = (chat, uid)
            if not (
                msg.get("file")
                and self.draft
                and self.draft["kind"] == "zip"
                and self.draft["session"] == session
                and self.auth.get(session, 0) > time.monotonic()
            ):
                return
            # A forwarded backup caption must never be treated as an admin command.
            text = ""
        cmd = normalize(text)

        async def send(value):
            checked(await self.bot.send_message(chat, value))

        if cmd == "/myid":
            return await send(f"شناسه حساب تو برای ADMIN_ID\n{uid}")
        if cmd == "/start":
            return await send(
                "برای ثبت نام و آیدی عمومی از روبیکا و نمایش در آمار گروه‌ها /profile بفرست. برای دریافت شناسهٔ خودت /myid را بفرست."
            )
        if cmd in {"/profile", "پروفایلم"}:
            return await self.sync_handle(chat, msg)
        if not OWNER_UID or uid != OWNER_UID or not PANEL_PASSWORD:
            if cmd == "/admin":
                return await send(
                    "پنل فقط برای حساب تعیین‌شده در ADMIN_ID باز می‌شود. شناسه خودت را با /myid بگیر."
                )
            return
        now = time.monotonic()
        session = (chat, uid)
        if cmd == "/exit" or cmd == "خروج":
            self.clear_draft()
            self.password_request = (None, 0)
            self.revoke_download()
            self.auth.clear()
            return await send("از پنل خارج شدی.")
        if cmd == "/admin":
            self.clear_draft()
            if self.auth.get(session, 0) > now:
                return await send(PANEL)
            self.password_request = (session, now + 90)
            return await send("🔐 تا ۹۰ ثانیه رمز پنل را در همین گفت‌وگوی خصوصی بفرست.")
        if self.auth.get(session, 0) <= now:
            pending, deadline = self.password_request
            if pending != session or deadline <= now:
                if cmd.startswith(
                    ("تایید ", "تأیید ", "بازیابی", "پیام همگانی", "بازگشت بکاپ")
                ):
                    return await send(
                        "اول با /admin وارد پنل شو و درخواست را دوباره بفرست."
                    )
                return
            self.password_request = (None, 0)
            try:
                await self.bot.delete_message(chat, str(msg["message_id"]))
            except Exception:
                pass
            if text != PANEL_PASSWORD:
                return await send("رمز درست نبود. دوباره /admin بفرست.")
            self.clear_draft()
            self.auth[session] = now + 900
            return await send(PANEL)
        if cmd in {"دانلود بکاپ", "لینک بکاپ", "/download"}:
            self.clear_draft()
            return await send(self.fresh_download())
        if cmd not in {
            "خاموش",
            "روشن",
            "خاموش کردن بات",
            "روشن کردن بات",
        } and await self.actions(session, cmd, text, msg, send):
            return
        if cmd in {"خاموش", "روشن", "خاموش کردن بات", "روشن کردن بات"}:
            self.clear_draft()
            if cmd.startswith("خاموش"):
                self.stop_broadcast = True
            state = cmd.split()[0]
            self.change("power", state)
            return await send(
                "همه گروه‌ها و سخنگو متوقف شدند. پنل برای روشن کردن در دسترس است."
                if state == "خاموش"
                else "فعالیت ربات با تنظیمات قبلی گروه‌ها از سر گرفته شد."
            )
        if cmd in {"سخنگو روشن", "سخنگو خاموش"}:
            self.change("talk", cmd.split()[-1])
            return await send("✅ " + cmd)
        if cmd in {"بکاپ", "پشتیبان", "/backup", "بکاپ کامل"}:
            await send("📦 در حال تهیه نسخه پشتیبان…")
            error = await self.backup(chat)
            if error:
                return await send(error)
            return
        match = re.fullmatch(
            r"(گروه ها|گروهها|گروه|کاربران|وضعیت|آمار)(?: (\d{1,7}))?", cmd
        )
        if match:
            name = match[1]
            section = (
                "گروه ها"
                if name.startswith("گروه")
                else "وضعیت"
                if name == "آمار"
                else name
            )
            return await send(self.report(section, int(match[2] or 1)))
        if cmd.startswith("آموزش "):
            question, sep, answer = text.split(maxsplit=1)[1].partition("|")
            key = speech_key(question)
            if (
                not sep
                or not key
                or len(key) > 120
                or not answer.strip()
                or len(answer) > 700
                or violation({"text": answer})
            ):
                return await send("نمونه ← آموزش رنگ محبوبت چیه | آبی")
            self.change("reply:" + key, answer.strip())
            return await send("✅ پاسخ ذخیره شد.")
        if cmd.startswith("فراموش "):
            self.index.execute(
                "DELETE FROM panel WHERE bot=? AND key=?",
                (self.bot_id, "reply:" + speech_key(cmd[7:])),
            )
            return await send("پاسخ سفارشی حذف شد.")
        return await send(PANEL)

    async def dispatch(self, item):
        group = item.get("chat_id") or ""
        msg = item.get("new_message") or {}
        if not group.startswith("g"):
            if group.startswith("b") and item.get("type") == "NewMessage":
                if (
                    self.setting("power", "روشن") == "خاموش"
                    and str(msg.get("sender_id") or "") != OWNER_UID
                ):
                    return
                await self.private(group, msg)
            return
        if self.setting("power", "روشن") == "خاموش":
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
        if first or (
            not m.get("group_title") and command(msg.get("text") or "") in ACTIVATE
        ):
            try:
                info = (
                    checked(await asyncio.wait_for(self.bot.get_chat(group), 2)).get(
                        "chat"
                    )
                    or {}
                )
                if info.get("title"):
                    m.set("group_title", " ".join(info["title"].split())[:80])
            except Exception:
                pass
        await m.handle(item)

    async def batch(self, updates, started):
        # Keep each chat in delivery order while handling different groups concurrently.
        pending = {}
        for item in updates:
            chat = item.get("chat_id") or ""
            if chat.startswith(("g", "b")):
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

        queues = [items for key, items in pending.items() if key.startswith("g")]
        for start in range(0, len(queues), 12):
            await asyncio.gather(*(process(q) for q in queues[start : start + 12]))

        # Switch databases only after all group handlers have completed.
        for key, items in pending.items():
            if key.startswith("b"):
                await process(items)

    def close(self):
        self.revoke_download()
        self.clear_draft()
        if self.mailing and not self.mailing.done():
            self.mailing.cancel()
        for m in self.active.values():
            m.db.close()
        self.index.close()


async def run():
    os.chdir(ROOT)
    token = BOT_TOKEN
    if not token:
        sys.exit("توکن ربات را در ابتدای فایل یا در Railway تنظیم کن.")
    print("در حال اتصال به روبیکا…", flush=True)
    logging.disable(logging.INFO)
    from rubka import Robot

    bot = Robot(token=token, parse_mode=None, timeout=20)
    # Rubka 8.1.14 otherwise creates a connector with ssl=False.
    bot._aiohttp_session = aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=20)
    )
    groups = None
    runner = None
    try:
        try:
            bot_id = checked(await bot.get_me())["bot"]["bot_id"]
        except Exception as error:
            sys.exit(
                f"اتصال اولیه ناموفق بود. توکن و اینترنت را بررسی کن. {type(error).__name__}"
            )
        groups = Groups(bot, bot_id, ROOT)
        from aiohttp import web

        runner = web.AppRunner(groups.download_app(), access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "8080"))).start()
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
        if runner:
            await runner.cleanup()
        if groups:
            if groups.mailing:
                groups.mailing.cancel()
                await asyncio.gather(groups.mailing, return_exceptions=True)
            groups.close()
        await bot.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
