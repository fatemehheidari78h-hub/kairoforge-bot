import base64
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import requests
from docx import Document

# ==============================================================================
#  ✦ KAIROFORGE BOT — FULL EDITION ✦
#  Developer: مصطفى ابن البصرة | Handle: @V6v5V | Channel: @V65VV
# ==============================================================================

BOT_TOKEN = (os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY_VALUE") or "").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "kairoforge_secret").strip()
PORT = int(os.getenv("PORT", "8080"))

CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "V65VV").strip().lstrip("@")
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "V6v5V").strip().lstrip("@")
OWNER_ID_RAW = os.getenv("OWNER_ID", "").strip()
OWNER_ID = int(OWNER_ID_RAW) if OWNER_ID_RAW.isdigit() else None

MAX_CONCURRENT_AI = int(os.getenv("MAX_CONCURRENT_AI", "4"))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_DOC_CHARS = 50000
TEXT_EXTS = (".txt", ".md", ".csv", ".json")

# التحميل من تيك توك وانستغرام
INSTAGRAM_SESSIONID = os.getenv("INSTAGRAM_SESSIONID", "").strip()
MAX_UPLOAD_MB = 49  # حد تيليجرام للبوتات 50 ميغابايت
MAX_MEDIA_ITEMS = 10
DOWNLOAD_TIMEOUT = 150
DOWNLOAD_PREFIX = "kairoforge-dl-"
DOWNLOAD_SEMAPHORE = threading.BoundedSemaphore(2)
MEDIA_HOSTS = ("tiktok.com", "instagram.com")
VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".webm")
PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".webp")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN or TELEGRAM_BOT_TOKEN is required")

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
AI_SEMAPHORE = threading.BoundedSemaphore(max(1, MAX_CONCURRENT_AI))
STATE_LOCK = threading.Lock()

USER_MODES = OrderedDict()
USER_LANG = OrderedDict()
USER_HISTORY = OrderedDict()
SEEN_UPDATES = OrderedDict()
USER_LOCKS = {}
MODEL_COOLDOWN = {}  # النموذج المزدحم -> متى نعود لتجربته أولاً
MAX_CACHE = 2000

MAX_NAME_LENGTH = 30

# الأقسام: المفتاح -> (الاسم، التلميح) لكل لغة
MODES = {
    "ai": {
        "ar": ("🤖 المساعد الذكي", "اسألني أي سؤال، وأرسل صورة إن أردت."),
        "en": ("🤖 Smart Assistant", "Ask me anything. You can send a photo too."),
    },
    "math": {
        "ar": ("🧮 الرياضيات", "أرسل المسألة كتابةً أو صورةً وسأحلها خطوة بخطوة."),
        "en": ("🧮 Mathematics", "Send the problem as text or a photo and I will solve it step by step."),
    },
    "physics": {
        "ar": ("⚛️ الفيزياء", "أرسل مسألة الفيزياء كتابةً أو صورةً: المعطيات ثم القانون ثم الحل."),
        "en": ("⚛️ Physics", "Send the physics problem as text or a photo: givens, law, then solution."),
    },
    "chemistry": {
        "ar": ("🧪 الكيمياء", "أرسل سؤال الكيمياء كتابةً أو صورةً وسأحله مع المعادلات والتفسير."),
        "en": ("🧪 Chemistry", "Send the chemistry question as text or a photo: equations and explanation included."),
    },
    "code": {
        "ar": ("💻 البرمجة", "أرسل الكود أو وصف البرنامج للمراجعة أو البناء."),
        "en": ("💻 Programming", "Send code or describe the program you want reviewed or built."),
    },
    "rewrite": {
        "ar": ("✍️ الصياغة والترجمة", "أرسل النص لإعادة صياغته أو تلخيصه أو ترجمته."),
        "en": ("✍️ Writing & Translation", "Send text to rewrite, summarize or translate."),
    },
    "quote": {
        "ar": ("📐 التسعير والمقاولات", "أرسل تفاصيل المشروع أو القياسات لحساب المواد والتكاليف."),
        "en": ("📐 Pricing & Construction", "Send project details or measurements to estimate materials and costs."),
    },
    "decode": {
        "ar": ("🔓 الفك والأمان", "أرسل النص أو الشيفرة أو الرابط لتحليله أو فك ترميزه."),
        "en": ("🔓 Decode & Security", "Send text, code or a link to analyze or decode."),
    },
    "download": {
        "ar": ("📥 تحميل ستوريات وفيديو", "أرسل رابط منشور أو ستوري من تيك توك أو انستغرام."),
        "en": ("📥 Story & Video Download", "Send a TikTok or Instagram post or story link."),
    },
    "decor": {
        "ar": ("✨ زخرفة الأسماء", "أرسل اسماً بالعربي أو الإنجليزي، ثم اضغط على أي شكل لنسخه."),
        "en": ("✨ Name Decoration", "Send a name in Arabic or English, then tap any style to copy it."),
    },
}

TEXT = {
    "ar": {
        "start": "▶️ بدء التشغيل",
        "menu": "📋 الأقسام",
        "lang": "🌐 English",
        "title": "✦ بوت كايرو فورج ✦",
        "tagline": "رياضيات • فيزياء • كيمياء • برمجة • زخرفة • أي سؤال",
        "section": "القسم الحالي",
        "dev": "المطور",
        "dev_name": "مصطفى ابن البصرة",
        "choose": "👇 اختر قسماً أو أرسل سؤالك مباشرة",
        "started": "✅ بدأ التشغيل",
        "activated": "تم التفعيل",
        "lang_set": "✅ صارت اللغة العربية",
        "status_btn": "📊 حالة البوت",
        "owner_btn": "👤 المالك",
        "channel_btn": "📢 القناة",
        "clear_btn": "🧹 مسح المحادثة",
        "status": "📊 <b>حالة البوت</b>\n• البوت: ✅ يعمل\n• الذكاء الاصطناعي: {ai}\n• اللغة: العربية",
        "ai_on": "✅ متصل",
        "ai_off": "❌ غير مفعّل",
        "about": "👤 <b>معلومات البوت</b>\n• المالك: @{owner}\n• القناة: @{channel}\n• المطور: {dev}",
        "cleared": "🧹 تم مسح سجل المحادثة.",
        "join": (
            "🔒 <b>البوت مقفل</b>\n\n"
            "<blockquote>حتى ينفتح البوت اشترك بقناة المطور @{channel}</blockquote>\n"
            "1️⃣ اضغط «اشترك بالقناة»\n"
            "2️⃣ ارجع واضغط «تحقق من الاشتراك»"
        ),
        "join_btn": "📢 اشترك بالقناة",
        "check_btn": "✅ تحقق من الاشتراك",
        "joined": "🎉 تم التحقق، انفتح البوت",
        "not_joined": "❌ بعدك ما مشترك. اشترك بالقناة ثم اضغط تحقق.",
        "name_rule": "✍️ أرسل اسماً بالعربي أو الإنجليزي لا يزيد على {max} حرفاً.",
        "decor_title": "✨ <b>{count} شكلاً — اضغط على أي شكل لنسخه</b>",
        "no_ai": "⚠️ حل الأسئلة غير مفعّل حالياً. على المالك إضافة مفتاح GEMINI_API_KEY.",
        "ai_error": "❌ تعذر الحصول على رد الآن. حاول بعد قليل.",
        "file_big": "⚠️ الملف كبير. الحد الأقصى 10 ميغابايت.",
        "file_fail": "❌ تعذر تحميل الملف. أرسله مرة ثانية.",
        "unsupported": "⚠️ أرسل نصاً أو صورة أو ملف PDF أو Word أو ملفاً نصياً.",
        "file_prompt": "لخص محتوى هذا الملف واستخرج أهم النقاط.",
        "file_unreadable": "❌ تعذرت قراءة الملف. تأكد أنه سليم ويحتوي على نص.",
        "photo_prompt": "حل ما في هذه الصورة واشرحه.",
        "cmd_start": "▶️ بدء التشغيل",
        "cmd_menu": "📋 الأقسام",
        "cmd_decor": "✨ زخرفة الأسماء",
        "cmd_lang": "🌐 تغيير اللغة",
        "cmd_clear": "🧹 مسح المحادثة",
        "cmd_about": "👤 معلومات البوت",
        "cmd_download": "📥 تحميل ستوريات وفيديو",
        "dl_wait": "⏳ جاري التحميل...",
        "dl_bad_link": "⚠️ أرسل رابطاً من تيك توك أو انستغرام.",
        "dl_fail": "❌ تعذر التحميل. تأكد أن الرابط صحيح والحساب عام، وأن حجم الفيديو أقل من 50 ميغابايت.",
        "dl_no_story": "⚠️ تحميل ستوريات انستغرام غير مفعّل حالياً.",
    },
    "en": {
        "start": "▶️ Start",
        "menu": "📋 Sections",
        "lang": "🌐 العربية",
        "title": "✦ KairoForge Bot ✦",
        "tagline": "Math • Physics • Chemistry • Code • Decoration • Any question",
        "section": "Current section",
        "dev": "Developer",
        "dev_name": "Mustafa Ibn Al-Basra",
        "choose": "👇 Pick a section or just send your question",
        "started": "✅ Started",
        "activated": "Activated",
        "lang_set": "✅ Language set to English",
        "status_btn": "📊 Bot Status",
        "owner_btn": "👤 Owner",
        "channel_btn": "📢 Channel",
        "clear_btn": "🧹 Clear Chat",
        "status": "📊 <b>Bot Status</b>\n• Bot: ✅ Running\n• AI: {ai}\n• Language: English",
        "ai_on": "✅ Connected",
        "ai_off": "❌ Not enabled",
        "about": "👤 <b>About this bot</b>\n• Owner: @{owner}\n• Channel: @{channel}\n• Developer: {dev}",
        "cleared": "🧹 Chat history cleared.",
        "join": (
            "🔒 <b>The bot is locked</b>\n\n"
            "<blockquote>Join the developer's channel @{channel} to unlock it</blockquote>\n"
            "1️⃣ Tap “Join Channel”\n"
            "2️⃣ Come back and tap “Verify”"
        ),
        "join_btn": "📢 Join Channel",
        "check_btn": "✅ Verify",
        "joined": "🎉 Verified, the bot is unlocked",
        "not_joined": "❌ You have not joined yet. Join the channel, then tap Verify.",
        "name_rule": "✍️ Send a name in Arabic or English, up to {max} characters.",
        "decor_title": "✨ <b>{count} styles — tap any one to copy it</b>",
        "no_ai": "⚠️ Question solving is not enabled yet. The owner needs to add GEMINI_API_KEY.",
        "ai_error": "❌ Could not get an answer right now. Please try again shortly.",
        "file_big": "⚠️ The file is too large. The limit is 10 MB.",
        "file_fail": "❌ Could not download the file. Please send it again.",
        "unsupported": "⚠️ Send text, a photo, a PDF, a Word file or a text file.",
        "file_prompt": "Summarize this file and list the key points.",
        "file_unreadable": "❌ Could not read the file. Check that it is valid and contains text.",
        "photo_prompt": "Solve and explain what is in this image.",
        "cmd_start": "▶️ Start",
        "cmd_menu": "📋 Sections",
        "cmd_decor": "✨ Name decoration",
        "cmd_lang": "🌐 Change language",
        "cmd_clear": "🧹 Clear chat",
        "cmd_about": "👤 About the bot",
        "cmd_download": "📥 Download stories & videos",
        "dl_wait": "⏳ Downloading...",
        "dl_bad_link": "⚠️ Send a TikTok or Instagram link.",
        "dl_fail": "❌ Download failed. Check that the link is correct, the account is public and the video is under 50 MB.",
        "dl_no_story": "⚠️ Instagram story downloads are not enabled yet.",
    },
}

DEFAULT_LANG = "ar"
COMMAND_NAMES = ("start", "menu", "download", "decor", "lang", "clear", "about")

# الحروف التي تتصل بالحرف الذي بعدها، وهي وحدها التي تقبل التطويل
JOINING_LETTERS = set("ئبتثجحخسشصضطظعغفقكلمنهيپچڤگکی")
ARABIC_MARKS = set("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670\u0640")

MODEL_FALLBACKS = [
    GEMINI_MODEL,
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
]


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    if BOT_TOKEN:
        msg = msg.replace(BOT_TOKEN, "***")
    print(f"[{ts}] {msg}", flush=True)


def get_user_lock(user_id):
    with STATE_LOCK:
        if user_id not in USER_LOCKS:
            USER_LOCKS[user_id] = threading.Lock()
        return USER_LOCKS[user_id]


def cache_set(store: OrderedDict, key, value) -> None:
    store[key] = value
    store.move_to_end(key)
    while len(store) > MAX_CACHE:
        store.popitem(last=False)


def tg_call(method: str, payload: dict) -> dict:
    try:
        r = requests.post(
            f"{TELEGRAM_API}/{method}",
            json=payload,
            timeout=25
        )

        try:
            data = r.json()
        except Exception:
            log(
                f"TG non-JSON on {method}: "
                f"status={r.status_code} body={r.text[:200]}"
            )
            return {"ok": False, "error": r.text[:200]}

        if not data.get("ok"):
            log(f"TG API error on {method}: {data}")

        return data

    except requests.RequestException as e:
        log(f"TG request exception on {method}: {e}")
        return {"ok": False, "error": "request failed"}

    except Exception as e:
        log(f"TG unexpected exception on {method}: {e}")
        return {"ok": False, "error": "request failed"}


def is_arabic_letter(ch: str) -> bool:
    return "\u0621" <= ch <= "\u064a" or "\u0671" <= ch <= "\u06d3"


def stretch(name: str, filler: str) -> str:
    out = []
    for i, ch in enumerate(name):
        out.append(ch)
        nxt = name[i + 1] if i + 1 < len(name) else ""
        # لا نفصل اللام عن الألف حتى يبقى شكل "لا" سليماً
        if (ch in JOINING_LETTERS and nxt and is_arabic_letter(nxt)
                and nxt != "ء" and not (ch == "ل" and nxt in "اأإآ")):
            out.append(filler)
    return "".join(out)


def add_marks(name: str, marks: str) -> str:
    out = []
    count = 0
    for ch in name:
        out.append(ch)
        if is_arabic_letter(ch):
            out.append(marks[count % len(marks)])
            count += 1
    return "".join(out)


ARABIC_FRAMES = [
    "『 {} 』", "【 {} 】", "《 {} 》", "﴾ {} ﴿", "꧁༺ {} ༻꧂", "꧁ {} ꧂",
    "★彡 {} 彡★", "༄ {} ༄", "•°¯`•• {} ••´¯°•", "♛ {} ♛", "👑 {} 👑",
    "❖ {} ❖", "✿ {} ✿", "❀ {} ❀", "➳ {} ➳", "🦅 {} 🦅", "⚔️ {} ⚔️",
    "🌹 {} 🌹", "◥꧁ {} ꧂◤", "ღ {} ღ", "✦•┈ {} ┈•✦", "▁ ▂ ▄ {} ▄ ▂ ▁",
    "⫷ {} ⫸", "𓆩 {} 𓆪", "𓂀 {} 𓂀",
]


def latin_map(upper: int, lower: int, holes: dict = None) -> dict:
    table = {}
    for i in range(26):
        table[ord("A") + i] = chr(upper + i)
        table[ord("a") + i] = chr(lower + i)
    for letter, fancy in (holes or {}).items():
        table[ord(letter)] = fancy
    return table


LATIN_FONTS = [
    latin_map(0x1D400, 0x1D41A),                       # bold
    latin_map(0x1D468, 0x1D482),                       # bold italic
    latin_map(0x1D4D0, 0x1D4EA),                       # bold script
    latin_map(0x1D56C, 0x1D586),                       # bold fraktur
    latin_map(0x1D504, 0x1D51E, {"C": "ℭ", "H": "ℌ", "I": "ℑ", "R": "ℜ", "Z": "ℨ"}),
    latin_map(0x1D538, 0x1D552, {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}),
    latin_map(0x1D5D4, 0x1D5EE),                       # sans bold
    latin_map(0x1D63C, 0x1D656),                       # sans bold italic
    latin_map(0x1D670, 0x1D68A),                       # monospace
    latin_map(0xFF21, 0xFF41),                         # full width
    latin_map(0x24B6, 0x24D0),                         # circled
    latin_map(0x1F130, 0x1F130),                       # squared
    latin_map(0x1F170, 0x1F170),                       # filled squared
    str.maketrans("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                  "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ" * 2),
]


def decorate_name(name: str) -> list:
    name = "".join(ch for ch in name if ch not in ARABIC_MARKS)

    if not any(is_arabic_letter(ch) for ch in name):
        styles = [name.translate(font) for font in LATIN_FONTS]
        bold_script = name.translate(LATIN_FONTS[2])
        styles += [frame.format(bold_script) for frame in ARABIC_FRAMES]
        return styles

    long_name = stretch(name, "ـ")
    styles = [
        long_name,
        stretch(name, "ــــ"),
        add_marks(name, "\u064e\u064f\u0650"),
        add_marks(long_name, "\u0651\u064e"),
        add_marks(name, "\u0652"),
        add_marks(name, "\u064b\u064c\u064d"),
        add_marks(long_name, "\u0670"),
        stretch(name, "ـ۪۫"),
        stretch(name, "ـ۫͜"),
        stretch(name, "ـ͢"),
        stretch(name, "ـہ"),
        " ".join(name),
    ]
    bases = [long_name, add_marks(long_name, "\u0650"), name, add_marks(name, "\u064f")]
    styles += [frame.format(bases[i % len(bases)]) for i, frame in enumerate(ARABIC_FRAMES)]
    return styles


def get_lang(chat_id: int) -> str:
    with STATE_LOCK:
        lang = USER_LANG.get(chat_id)
    if lang:
        return lang

    # بعد إعادة التشغيل نسترجع اللغة من قائمة الأوامر المحفوظة لدى تيليجرام
    res = tg_call("getMyCommands", {"scope": {"type": "chat", "chat_id": chat_id}})
    commands = res.get("result") or []
    lang = DEFAULT_LANG
    if any(c.get("description") == TEXT["en"]["cmd_start"] for c in commands):
        lang = "en"

    with STATE_LOCK:
        cache_set(USER_LANG, chat_id, lang)
    return lang


def command_list(lang: str) -> list:
    return [{"command": c, "description": TEXT[lang][f"cmd_{c}"]} for c in COMMAND_NAMES]


def set_lang(chat_id: int, lang: str) -> None:
    with STATE_LOCK:
        cache_set(USER_LANG, chat_id, lang)
    # لا نكمل المحادثة السابقة بلغة مختلفة (دون انتظار رد قيد التجهيز)
    with STATE_LOCK:
        USER_HISTORY.pop(chat_id, None)
    tg_call("setMyCommands", {
        "commands": command_list(lang),
        "scope": {"type": "chat", "chat_id": chat_id},
    })


def get_mode(chat_id: int) -> str:
    with STATE_LOCK:
        return USER_MODES.get(chat_id, "ai")


def set_mode(chat_id: int, mode: str) -> None:
    with STATE_LOCK:
        cache_set(USER_MODES, chat_id, mode)


def send(chat_id: int, text: str, markup: dict = None) -> dict:
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if markup:
        payload["reply_markup"] = markup
    return tg_call("sendMessage", payload)


def button(text: str, data: str = None, url: str = None, style: str = None) -> dict:
    out = {"text": text}
    if data:
        out["callback_data"] = data
    if url:
        out["url"] = url
    if style:
        out["style"] = style
    return out


def reply_keyboard(lang: str) -> dict:
    # لوحة ثابتة تبقى أسفل المحادثة
    t = TEXT[lang]
    return {
        "keyboard": [
            [button(t["start"], style="success"), button(t["menu"], style="primary")],
            [button(MODES["download"][lang][0], style="success")],
            [button(MODES["math"][lang][0]), button(MODES["physics"][lang][0])],
            [button(MODES["decor"][lang][0]), button(t["lang"], style="primary")],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def main_keyboard(lang: str, active: str = "ai") -> dict:
    t = TEXT[lang]

    def mode_button(key):
        return button(MODES[key][lang][0], f"mode:{key}",
                      style="success" if key == active else "primary")

    rows = [[mode_button("ai")], [mode_button("download")]]
    keys = ["math", "physics", "chemistry", "code", "rewrite", "quote", "decode"]
    rows += [[mode_button(k) for k in keys[i:i + 2]] for i in range(0, len(keys), 2)]
    rows += [
        [mode_button("decor")],
        [button(t["lang"], "toggle_lang"), button(t["status_btn"], "status")],
        [button(t["clear_btn"], "clear", style="danger")],
    ]
    links = []
    if OWNER_USERNAME:
        links.append(button(t["owner_btn"], url=f"https://t.me/{OWNER_USERNAME}"))
    if CHANNEL_USERNAME:
        links.append(button(t["channel_btn"], url=f"https://t.me/{CHANNEL_USERNAME}"))
    if links:
        rows.append(links)
    return {"inline_keyboard": rows}


def send_join_gate(chat_id: int) -> None:
    lang = get_lang(chat_id)
    t = TEXT[lang]
    send(chat_id, t["join"].format(channel=CHANNEL_USERNAME), {"inline_keyboard": [
        [button(t["join_btn"], url=f"https://t.me/{CHANNEL_USERNAME}", style="primary")],
        [button(t["check_btn"], "check_join", style="success")],
    ]})


def banner_text(chat_id: int) -> str:
    lang = get_lang(chat_id)
    t = TEXT[lang]
    title, hint = MODES.get(get_mode(chat_id), MODES["ai"])[lang]
    return (
        f"<b>{t['title']}</b>\n"
        f"<i>{t['tagline']}</i>\n\n"
        f"<blockquote><b>{t['section']}:</b> {title}\n{hint}</blockquote>\n"
        f"{t['choose']}\n\n"
        f"<i>{t['dev']}: {t['dev_name']}</i>"
    )


def send_panel(chat_id: int) -> None:
    send(chat_id, banner_text(chat_id), main_keyboard(get_lang(chat_id), get_mode(chat_id)))


def send_decorated_name(chat_id: int, name: str) -> None:
    lang = get_lang(chat_id)
    t = TEXT[lang]
    if (len(name) > MAX_NAME_LENGTH or "\n" in name
            or not any(is_arabic_letter(ch) or ch.isascii() and ch.isalpha() for ch in name)):
        send(chat_id, t["name_rule"].format(max=MAX_NAME_LENGTH), reply_keyboard(lang))
        return

    styles = decorate_name(name)
    message = t["decor_title"].format(count=len(styles))

    for style in styles:
        line = f"<code>{html.escape(style)}</code>"
        if len(message) + len(line) > 3500:
            send(chat_id, message)
            message = line
        else:
            message += "\n\n" + line

    send(chat_id, message, reply_keyboard(lang))


def is_channel_member(user_id: int) -> bool:
    if not CHANNEL_USERNAME:
        return True

    if OWNER_ID and user_id == OWNER_ID:
        return True

    res = tg_call(
        "getChatMember",
        {
            "chat_id": f"@{CHANNEL_USERNAME}",
            "user_id": user_id
        }
    )

    if not res.get("ok"):
        reason = str(res.get("description", "")).lower()
        # الاشتراك إجباري: إذا تعذر التحقق يبقى البوت مقفلاً
        log(
            f"Membership check failed for user={user_id}: {reason} "
            f"(the bot must be an admin in @{CHANNEL_USERNAME})"
        )
        return False

    member = res.get("result", {})
    status = member.get("status", "")

    if status in ("creator", "administrator", "member"):
        return True

    if status == "restricted":
        return bool(member.get("is_member", False))

    return False


MODE_PROMPTS = {
    "ai": "Answer any question directly and accurately.",
    "math": "You are an expert mathematician. Solve step by step, verify the result, and state the final answer clearly.",
    "physics": "You are an expert physicist. List the givens, the required quantity and the laws used, solve step by step with units, then state the final answer.",
    "chemistry": "You are an expert chemist. Solve step by step, write balanced equations, explain the reasoning and state the final answer.",
    "code": "You are a senior software engineer. Give working code in fenced code blocks and explain briefly.",
    "rewrite": "You rewrite, summarize, format and translate text professionally.",
    "quote": "You estimate construction materials, quantities and costs. State every assumption and show the calculations.",
    "decode": "You analyze and decode text, code and links for legitimate and defensive purposes.",
}


def ask_gemini(payload: dict, model: str):
    return requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        # المفتاح في الترويسة حتى لا يظهر داخل رسائل الأخطاء
        headers={"x-goog-api-key": GEMINI_API_KEY},
        json=payload,
        timeout=45,
    )


def _call_gemini(chat_id: int, prompt: str, attachment: dict = None) -> str:
    lang = get_lang(chat_id)
    if not GEMINI_API_KEY:
        return TEXT[lang]["no_ai"]

    mode_key = get_mode(chat_id)
    with STATE_LOCK:
        history = list(USER_HISTORY.get(chat_id, []))

    language = "Arabic" if lang == "ar" else "English"
    system_instruction = (
        "You are KairoForge AI assistant developed by مصطفى ابن البصرة (Mustafa Ibn Al-Basra). "
        f"{MODE_PROMPTS.get(mode_key, MODE_PROMPTS['ai'])} "
        f"Always reply entirely in {language}, whatever language the question or image is in. "
        "Your reply is shown in Telegram: never use LaTeX or tables, write formulas with "
        "plain Unicode symbols (×, ÷, √, ², π, ∫, Δ)."
    )

    parts = [{"text": prompt}]
    if attachment:
        parts.append({"inline_data": attachment})

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": history[-6:] + [{"role": "user", "parts": parts}],
        "generationConfig": {"maxOutputTokens": 16384},
    }

    models = list(dict.fromkeys(m for m in MODEL_FALLBACKS if m))
    # النماذج المزدحمة مؤخراً تُجرَّب أخيراً حتى لا ينتظر المستخدم
    models.sort(key=lambda m: MODEL_COOLDOWN.get(m, 0) > time.time())

    for model in models:
        try:
            r = ask_gemini(payload, model)

            if r.status_code != 200:
                log(f"Gemini error [{model}] -> HTTP {r.status_code}: {r.text[:240]}")
                if r.status_code in (429, 500, 503):
                    MODEL_COOLDOWN[model] = time.time() + 300
                if r.status_code in (401, 403):
                    break
                continue

            candidates = r.json().get("candidates") or [{}]
            answer = "".join(
                p.get("text", "")
                for p in candidates[0].get("content", {}).get("parts", [])
                if not p.get("thought")
            ).strip()

            if answer:
                history += [
                    {"role": "user", "parts": [{"text": prompt}]},
                    {"role": "model", "parts": [{"text": answer}]},
                ]
                with STATE_LOCK:
                    cache_set(USER_HISTORY, chat_id, history[-12:])
                return answer

            log(f"Gemini empty response [{model}]")

        except (requests.RequestException, ValueError) as e:
            MODEL_COOLDOWN[model] = time.time() + 300
            log(f"Gemini connection error [{model}] -> {e}")

    return TEXT[lang]["ai_error"]


def call_gemini(chat_id: int, prompt: str, attachment: dict = None) -> str:
    # منع تداخل طلبات المستخدم الواحد وضياع سجل المحادثة
    with get_user_lock(chat_id):
        return _call_gemini(chat_id, prompt, attachment)


def split_text(text: str, limit: int = 3000) -> list:
    chunks = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunk, text = text[:cut], text[cut:].lstrip("\n")
        # إذا انقطع مقطع كود نغلقه ونفتحه في الرسالة التالية
        if chunk.count("```") % 2:
            chunk += "\n```"
            text = "```\n" + text
        chunks.append(chunk)
    chunks.append(text)
    return chunks


def to_html(text: str) -> str:
    out = []
    for i, part in enumerate(text.split("```")):
        if i % 2:
            code = re.sub(r"\A[\w+#.-]*\n", "", part)
            out.append(f"<pre>{html.escape(code.strip(chr(10)))}</pre>")
            continue
        for j, piece in enumerate(re.split(r"`([^`\n]+)`", part)):
            piece = html.escape(piece)
            if j % 2:
                out.append(f"<code>{piece}</code>")
                continue
            piece = re.sub(r"(?m)^#{1,6}\s+(.+)$", lambda m: "<b>" + m.group(1).replace("**", "") + "</b>", piece)
            piece = re.sub(r"\*\*([^\n]+?)\*\*", r"<b>\1</b>", piece)
            piece = re.sub(r"(?m)^(\s*)[*-] ", r"\1• ", piece)
            out.append(piece)
    return "".join(out)


def send_answer(chat_id: int, reply: str) -> None:
    for chunk in split_text(reply):
        if not send(chat_id, to_html(chunk)).get("ok"):
            tg_call("sendMessage", {"chat_id": chat_id, "text": chunk})


def download_file(file_id: str):
    info = tg_call("getFile", {"file_id": file_id})
    path = info.get("result", {}).get("file_path")
    if not path:
        return None
    try:
        r = requests.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{path}", timeout=45)
        r.raise_for_status()
        return r.content
    except requests.RequestException as e:
        log(f"File download failed: {type(e).__name__}")
        return None


def document_text(content: bytes, kind: str) -> str:
    """نص ملف Word أو ملف نصي، وسلسلة فارغة إذا تعذرت قراءته."""
    try:
        if kind == "docx":
            # ملف docx مضغوط: نرفض ما يتضخم كثيراً عند فكه
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 5 * MAX_FILE_BYTES:
                    return ""
            document = Document(io.BytesIO(content))
            lines = [p.text for p in document.paragraphs]
            lines += [" | ".join(c.text for c in row.cells)
                      for table in document.tables for row in table.rows]
            text = "\n".join(lines)
        else:
            text = content.decode("utf-8-sig", errors="replace")
    except Exception as e:
        log(f"Document read failed: {type(e).__name__}")
        return ""
    return text.strip()[:MAX_DOC_CHARS]


def answer_question(chat_id: int, prompt: str, media: tuple = None) -> None:
    done = threading.Event()

    def keep_typing():
        while not done.is_set():
            tg_call("sendChatAction", {"chat_id": chat_id, "action": "typing"})
            done.wait(4.5)

    threading.Thread(target=keep_typing, daemon=True).start()

    try:
        with AI_SEMAPHORE:
            attachment = None
            if media and GEMINI_API_KEY:
                content = download_file(media[0])
                if content is None:
                    send(chat_id, TEXT[get_lang(chat_id)]["file_fail"])
                    return
                mime = media[1]
                if mime in ("docx", "text"):
                    text = document_text(content, mime)
                    if not text:
                        send(chat_id, TEXT[get_lang(chat_id)]["file_unreadable"])
                        return
                    mime, content = "text/plain", text.encode()
                attachment = {"mime_type": mime, "data": base64.b64encode(content).decode()}
            reply = call_gemini(chat_id, prompt, attachment)
        done.set()
        send_answer(chat_id, reply)
    except Exception as e:
        log(f"Worker exception chat={chat_id}: {e}")
        send(chat_id, TEXT[get_lang(chat_id)]["ai_error"])
    finally:
        done.set()


def find_media_link(text: str):
    """أول رابط تيك توك أو انستغرام في النص، وإلا None."""
    for raw in re.findall(r"https?://[^\s<>\"']+", text):
        try:
            url = urlsplit(raw)
            host = (url.hostname or "").lower()
            if url.username or url.port:
                continue
        except ValueError:
            continue
        if any(host == h or host.endswith("." + h) for h in MEDIA_HOSTS):
            return url._replace(scheme="https").geturl()
    return None


def media_files(folder: str) -> list:
    found = []
    for root, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(root, name)
            if not name.lower().endswith(VIDEO_EXTS + PHOTO_EXTS):
                continue
            # بعض المواقع ترجع ملفاً وهمياً من بضعة بايتات بدل الفيديو
            if os.path.getsize(path) < 1024:
                os.remove(path)
                continue
            found.append(path)
    return sorted(found)


def run_downloader(args: list, work: str) -> None:
    # كل ما تكتبه الأداة يبقى داخل المجلد المؤقت، ولا تصلها مفاتيح البوت
    env = {"PATH": os.environ.get("PATH", ""), "HOME": work,
           "XDG_CACHE_HOME": work, "XDG_CONFIG_HOME": work, "TMPDIR": work}
    try:
        result = subprocess.run(
            [sys.executable, "-m", *args], cwd=work, env=env,
            capture_output=True, text=True, timeout=DOWNLOAD_TIMEOUT,
        )
        if result.returncode:
            # نحذف الروابط حتى لا يبقى أثر لما طلبه المستخدم في السجل
            error = re.sub(r"https?://\S+", "<url>", result.stderr.strip())[-300:]
            log(f"{args[0]} failed: {error}")
    except subprocess.TimeoutExpired:
        log(f"{args[0]} timed out")


def fetch_media(url: str, work: str) -> list:
    out = os.path.join(work, "out")
    os.makedirs(out)
    instagram = urlsplit(url).hostname.endswith("instagram.com")

    cookies = []
    if instagram and INSTAGRAM_SESSIONID:
        path = os.path.join(work, "cookies.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("# Netscape HTTP Cookie File\n"
                    f".instagram.com\tTRUE\t/\tTRUE\t2147483647\tsessionid\t{INSTAGRAM_SESSIONID}\n")
        cookies = ["--cookies", path]

    ytdlp = [
        "yt_dlp", "--ignore-config", "--no-cache-dir", "--quiet", "--no-part",
        "--playlist-end", str(MAX_MEDIA_ITEMS),
        "--max-filesize", f"{MAX_UPLOAD_MB}M",
        # ملف واحد جاهز بالصوت، و H.264 أولاً حتى يشتغل داخل تيليجرام
        # تيك توك يرجع ملفاً وهمياً للصيغ المنتهية بـ -1 لذلك نفضّل -0
        "-f", "b[vcodec^=h264][format_id$=-0]/b[vcodec^=h264]/b[vcodec^=avc]/b",
        "-o", os.path.join(out, "%(autonumber)03d.%(ext)s"),
        *cookies, "--", url,
    ]
    gallery = [
        "gallery_dl", "--config-ignore", "-o", "downloader.part=false",
        "--range", f"1-{MAX_MEDIA_ITEMS}",
        "--filesize-max", f"{MAX_UPLOAD_MB}M",
        "-D", out, *cookies, "--", url,
    ]

    # انستغرام مع جلسة: gallery-dl يجلب الصور والفيديو والستوريات
    order = [gallery, ytdlp] if cookies else [ytdlp, gallery]
    for args in order:
        run_downloader(args, work)
        files = media_files(out)
        if files:
            return files[:MAX_MEDIA_ITEMS]
    return []


def upload_media(chat_id: int, path: str) -> bool:
    if os.path.getsize(path) > MAX_UPLOAD_MB * 1024 * 1024:
        return False
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTS:
        attempts = [("sendVideo", "video"), ("sendDocument", "document")]
    else:
        attempts = [("sendPhoto", "photo"), ("sendDocument", "document")]

    for method, field in attempts:
        try:
            with open(path, "rb") as f:
                r = requests.post(
                    f"{TELEGRAM_API}/{method}",
                    data={"chat_id": chat_id},
                    files={field: (f"kairoforge{ext}", f)},
                    timeout=180,
                )
            if r.json().get("ok"):
                return True
            log(f"Upload rejected by {method}: HTTP {r.status_code}")
        except (requests.RequestException, ValueError) as e:
            log(f"Upload failed on {method}: {type(e).__name__}")
    return False


def download_media(chat_id: int, url: str) -> None:
    lang = get_lang(chat_id)
    t = TEXT[lang]
    parts = urlsplit(url)
    if (parts.hostname.endswith("instagram.com") and parts.path.startswith("/stories/")
            and not INSTAGRAM_SESSIONID):
        send(chat_id, t["dl_no_story"], reply_keyboard(lang))
        return

    status = send(chat_id, t["dl_wait"]).get("result", {}).get("message_id")
    try:
        # المجلد المؤقت يُحذف بكل ما فيه فور الخروج من هذا المقطع، حتى عند الخطأ
        with DOWNLOAD_SEMAPHORE, tempfile.TemporaryDirectory(prefix=DOWNLOAD_PREFIX) as work:
            sent = 0
            for path in fetch_media(url, work):
                tg_call("sendChatAction", {"chat_id": chat_id, "action": "upload_video"})
                sent += upload_media(chat_id, path)
                os.remove(path)
        if not sent:
            send(chat_id, t["dl_fail"], reply_keyboard(lang))
    except Exception as e:
        log(f"Download exception: {type(e).__name__}")
        send(chat_id, t["dl_fail"], reply_keyboard(lang))
    finally:
        if status:
            tg_call("deleteMessage", {"chat_id": chat_id, "message_id": status})


def remove_leftover_downloads() -> None:
    # إذا توقف البوت أثناء تحميل، ننظف البقايا عند التشغيل التالي
    base = tempfile.gettempdir()
    for name in os.listdir(base):
        if name.startswith(DOWNLOAD_PREFIX):
            shutil.rmtree(os.path.join(base, name), ignore_errors=True)


def toggle_language(chat_id: int) -> str:
    lang = "en" if get_lang(chat_id) == "ar" else "ar"
    set_lang(chat_id, lang)
    # رسالة جديدة حتى تتبدل لوحة الأزرار السفلية أيضاً
    send(chat_id, TEXT[lang]["lang_set"], reply_keyboard(lang))
    return lang


def clear_history(chat_id: int) -> None:
    with get_user_lock(chat_id):
        with STATE_LOCK:
            USER_HISTORY.pop(chat_id, None)
    send(chat_id, TEXT[get_lang(chat_id)]["cleared"])


def handle_callback(cq: dict) -> None:
    data = cq.get("data", "")
    msg = cq.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    msg_id = msg.get("message_id")
    user_id = cq.get("from", {}).get("id", chat_id)

    def answer(text: str = None, alert: bool = False):
        payload = {"callback_query_id": cq.get("id")}
        if text:
            payload["text"] = text
            payload["show_alert"] = alert
        tg_call("answerCallbackQuery", payload)

    def redraw():
        tg_call("editMessageText", {
            "chat_id": chat_id,
            "message_id": msg_id,
            "text": banner_text(chat_id),
            "parse_mode": "HTML",
            "reply_markup": main_keyboard(get_lang(chat_id), get_mode(chat_id)),
        })

    if not chat_id:
        answer()
        return

    lang = get_lang(chat_id)
    t = TEXT[lang]

    # كل الأزرار مقفلة على غير المشتركين
    if not is_channel_member(user_id):
        if data == "check_join":
            answer(t["not_joined"], alert=True)
        else:
            answer()
            send_join_gate(chat_id)
        return

    if data.startswith("mode:") and data[5:] in MODES:
        set_mode(chat_id, data[5:])
        answer(f"{t['activated']}: {MODES[data[5:]][lang][0]}")
        redraw()
    elif data == "toggle_lang":
        answer()
        toggle_language(chat_id)
        redraw()
    elif data == "status":
        answer()
        send(chat_id, t["status"].format(ai=t["ai_on"] if GEMINI_API_KEY else t["ai_off"]))
    elif data == "clear":
        answer()
        clear_history(chat_id)
    elif data == "check_join":
        answer(t["joined"])
        tg_call("deleteMessage", {"chat_id": chat_id, "message_id": msg_id})
        set_mode(chat_id, "ai")
        send(chat_id, t["joined"], reply_keyboard(lang))
        send_panel(chat_id)
    else:
        answer()


def button_action(text: str):
    """يعرف زر اللوحة السفلية بأي لغة كان: (الإجراء، لغة الزر)."""
    for lang, t in TEXT.items():
        actions = {
            t["start"]: "start",
            t["menu"]: "menu",
            t["lang"]: "lang",
            MODES["math"][lang][0]: "math",
            MODES["physics"][lang][0]: "physics",
            MODES["decor"][lang][0]: "decor",
            MODES["download"][lang][0]: "download",
        }
        if text in actions:
            return actions[text], lang
    return None, None


def handle_message(msg: dict, update_id) -> None:
    chat_id = msg.get("chat", {}).get("id")
    user_id = msg.get("from", {}).get("id", chat_id)
    text = (msg.get("text") or msg.get("caption") or "").strip()

    media = None
    size = 0
    if msg.get("photo"):
        photo = msg["photo"][-1]
        media, size = (photo["file_id"], "image/jpeg"), photo.get("file_size", 0)
    elif msg.get("document"):
        doc = msg["document"]
        mime = doc.get("mime_type", "")
        ext = os.path.splitext(doc.get("file_name", ""))[1].lower()
        if ext == ".docx":
            mime = "docx"
        elif ext in TEXT_EXTS:
            mime = "text"
        if mime.startswith("image/") or mime in ("application/pdf", "docx", "text"):
            media, size = (doc["file_id"], mime), doc.get("file_size", 0)

    private = msg.get("chat", {}).get("type", "private") == "private"
    if not chat_id or not (text or media or (private and (msg.get("voice") or msg.get("document")))):
        return

    link = find_media_link(text)
    preview = "<media link>" if link else text[:40]
    log(f"Incoming update_id={update_id} chat={chat_id} text={preview!r}")

    command = ""
    if msg.get("text"):
        command = text.split()[0].split("@")[0].lower()

    action, button_lang = button_action(msg.get("text", "").strip())
    if button_lang and action != "lang" and button_lang != get_lang(chat_id):
        set_lang(chat_id, button_lang)

    lang = get_lang(chat_id)
    t = TEXT[lang]

    # الاشتراك الإجباري قبل أي أمر أو سؤال، ما عدا تغيير اللغة
    if not is_channel_member(user_id):
        if command == "/lang" or action == "lang":
            toggle_language(chat_id)
        send_join_gate(chat_id)
        return

    if command == "/start" or action == "start":
        # كل بدء تشغيل يرجع للوضع العام
        set_mode(chat_id, "ai")
        send(chat_id, t["started"], reply_keyboard(lang))
        send_panel(chat_id)
        return

    if command == "/menu" or action == "menu":
        send_panel(chat_id)
        return

    if command == "/lang" or action == "lang":
        toggle_language(chat_id)
        send_panel(chat_id)
        return

    if command in ("/owner", "/about"):
        send(chat_id, t["about"].format(
            owner=OWNER_USERNAME, channel=CHANNEL_USERNAME, dev=t["dev_name"]))
        return

    if command == "/clear":
        clear_history(chat_id)
        return

    commands = {"/decor": "decor", "/download": "download"}
    mode = commands.get(command) or (action if action in MODES else None)
    if mode:
        set_mode(chat_id, mode)
        title, hint = MODES[mode][lang]
        send(chat_id, f"<b>{title}</b>\n{hint}", reply_keyboard(lang))
        return

    # رابط لوحده في الوضع العام يُحمَّل مباشرة دون اختيار القسم
    current = get_mode(chat_id)
    bare_link = link and len(text.split()) == 1
    if not media and (current == "download" or (current == "ai" and bare_link)):
        if link:
            download_media(chat_id, link)
        else:
            send(chat_id, t["dl_bad_link"], reply_keyboard(lang))
        return

    if size > MAX_FILE_BYTES:
        send(chat_id, t["file_big"])
        return

    if not text and not media:
        send(chat_id, t["unsupported"])
        return

    if get_mode(chat_id) == "decor" and not media:
        send_decorated_name(chat_id, text)
        return

    default = "photo_prompt" if media and media[1].startswith("image/") else "file_prompt"
    answer_question(chat_id, text or t[default], media)


def handle_update(update: dict) -> None:
    try:
        update_id = update.get("update_id")

        if update_id is not None:
            with STATE_LOCK:
                if update_id in SEEN_UPDATES:
                    log(f"Duplicate update_id={update_id} skipped")
                    return

                cache_set(SEEN_UPDATES, update_id, True)

        if "callback_query" in update:
            handle_callback(update["callback_query"])
            return

        msg = update.get("message") or update.get("edited_message")
        if msg:
            handle_message(msg, update_id)

    except Exception as e:
        log(f"handle_update exception: {e}")


def setup_commands() -> None:
    # زر القائمة بجانب خانة الكتابة، ويظهر فيه أمر بدء التشغيل دائماً
    tg_call("setMyCommands", {"commands": command_list(DEFAULT_LANG)})
    tg_call("setChatMenuButton", {"menu_button": {"type": "commands"}})


def setup_webhook() -> None:
    if not WEBHOOK_URL:
        log(
            "WEBHOOK_URL is not set; "
            "skipping automatic setWebhook."
        )
        return

    target = f"{WEBHOOK_URL}/webhook"

    payload = {
        "url": target,
        "allowed_updates": ["message", "callback_query"]
    }

    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    res = tg_call("setWebhook", payload)

    log(f"setWebhook -> {target} | result={res}")


class Handler(BaseHTTPRequestHandler):

    def do_GET(self):
        if self.path in ("/", "/health"):
            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/plain; charset=utf-8"
            )
            self.end_headers()
            self.wfile.write(b"OK")
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        if WEBHOOK_SECRET:
            header_secret = self.headers.get(
                "X-Telegram-Bot-Api-Secret-Token",
                ""
            )

            if header_secret != WEBHOOK_SECRET:
                log(
                    f"Webhook 403 secret mismatch "
                    f"from {self.client_address}"
                )
                self.send_response(403)
                self.end_headers()
                return

        try:
            length = int(
                self.headers.get("Content-Length", "0")
            )

            if length <= 0:
                self.send_response(400)
                self.end_headers()
                return

            body = self.rfile.read(length)

            if len(body) != length:
                self.send_response(400)
                self.end_headers()
                return

            update = json.loads(body.decode("utf-8"))

            if not isinstance(update, dict):
                raise ValueError("Webhook update must be a JSON object")

        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as e:
            log(f"Webhook JSON error: {e}")
            self.send_response(400)
            self.end_headers()
            return

        except Exception as e:
            log(f"Webhook read error: {e}")
            self.send_response(400)
            self.end_headers()
            return

        self.send_response(200)
        self.send_header(
            "Content-Type",
            "application/json"
        )
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

        threading.Thread(
            target=handle_update,
            args=(update,),
            daemon=True
        ).start()

    def log_message(self, format, *args):
        return


def main() -> None:
    log(
        f"Starting KairoForge Bot on 0.0.0.0:{PORT} "
        f"| model={GEMINI_MODEL}"
    )

    remove_leftover_downloads()

    threading.Thread(
        target=setup_commands,
        daemon=True
    ).start()

    threading.Thread(
        target=setup_webhook,
        daemon=True
    ).start()

    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT),
        Handler
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("Bot shutdown requested.")
    finally:
        server.server_close()
        log("HTTP server stopped.")


if __name__ == "__main__":
    main()
