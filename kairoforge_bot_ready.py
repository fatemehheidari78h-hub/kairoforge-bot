import json
import os
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests

# ==============================================================================
#  ✦ KAIROFORGE BOT — FULL EDITION ✦
#  Developer: مصطفى ابن البصرة | Handle: @V6v5V | Channel: @V65VV
# ==============================================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "kairoforge_secret").strip()
PORT = int(os.getenv("PORT", "8080"))

CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "V65VV").strip().lstrip("@")
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "V6v5V").strip().lstrip("@")
OWNER_ID_RAW = os.getenv("OWNER_ID", "").strip()
OWNER_ID = int(OWNER_ID_RAW) if OWNER_ID_RAW.isdigit() else None

MAX_CONCURRENT_AI = int(os.getenv("MAX_CONCURRENT_AI", "4"))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required")

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
AI_SEMAPHORE = threading.BoundedSemaphore(max(1, MAX_CONCURRENT_AI))

USER_MODES = OrderedDict()
USER_LANG = OrderedDict()
USER_HISTORY = OrderedDict()
MAX_CACHE = 2000

MODES = {
    "ai": ("🤖 مساعد عام", "أرسل سؤالك أو فكرتك وسأجيبك بدقة ووضوح."),
    "solve": ("🧮 حل مسائل", "أرسل المسألة الرياضية أو البرمجية أو المنطقية خطوة بخطوة."),
    "decode": ("🔓 أدوات فك/أمان", "أرسل النص أو الشيفرة أو الرابط لفحصه أو تحليله أو فك ترميزه المسموح."),
    "code": ("💻 هندسة وأكواد", "أرسل الكود أو وصف السكربت (Python / PHP / JS) للمراجعة أو البناء."),
    "rewrite": ("✍️ صياغة وتنسيق", "أرسل النص لإعادة صياغته أو تلخيصه أو ترتيبه باحتراف."),
    "quote": ("📐 تسعير ومقاولات", "أرسل تفاصيل المشروع أو القياسات لحساب التكاليف والمواد."),
}

MODEL_FALLBACKS = [
    GEMINI_MODEL,
    "gemini-2.5-flash",
    "gemini-2.0-flash",
]


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def cache_set(store: OrderedDict, key, value) -> None:
    store[key] = value
    store.move_to_end(key)
    while len(store) > MAX_CACHE:
        store.popitem(last=False)


def tg_call(method: str, payload: dict) -> dict:
    try:
        r = requests.post(f"{TELEGRAM_API}/{method}", json=payload, timeout=25)
        data = r.json()
        if not data.get("ok"):
            log(f"TG API error on {method}: {data}")
        return data
    except Exception as e:
        log(f"TG request exception on {method}: {e}")
        return {"ok": False, "error": str(e)}


def main_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "🤖 مساعد عام", "callback_data": "mode:ai"},
                {"text": "🧮 حل مسائل", "callback_data": "mode:solve"},
            ],
            [
                {"text": "🔓 أدوات فك/أمان", "callback_data": "mode:decode"},
                {"text": "💻 هندسة وأكواد", "callback_data": "mode:code"},
            ],
            [
                {"text": "✍️ صياغة وتنسيق", "callback_data": "mode:rewrite"},
                {"text": "📐 تسعير ومقاولات", "callback_data": "mode:quote"},
            ],
            [
                {"text": "🌐 تغيير اللغة", "callback_data": "toggle_lang"},
                {"text": "📊 حالة النظام", "callback_data": "status"},
            ],
            [
                {"text": f"👤 الحساب الشخصي (@{OWNER_USERNAME})", "url": f"https://t.me/{OWNER_USERNAME}"},
            ],
            [
                {"text": f"📢 القناة الرسمية (@{CHANNEL_USERNAME})", "url": f"https://t.me/{CHANNEL_USERNAME}"},
            ],
        ]
    }


def banner_text(chat_id: int) -> str:
    lang = USER_LANG.get(chat_id, "ar")
    mode_key = USER_MODES.get(chat_id, "ai")
    mode_title, _ = MODES.get(mode_key, MODES["ai"])
    ai_state = "✅ متصل" if GEMINI_API_KEY else "❌ غير مضبوط"
    owner_line = f"@{OWNER_USERNAME}" + (f" | ID: `{OWNER_ID}`" if OWNER_ID else "")

    if lang == "en":
        return (
            "╔══════════════════════════════╗\n"
            "      ✦ KAIROFORGE HQ BOT ✦\n"
            "╚══════════════════════════════╝\n"
            f"• Active Mode: {mode_title}\n"
            f"• AI Engine: {ai_state} (`{GEMINI_MODEL}`)\n"
            f"• Owner: {owner_line}\n"
            f"• Channel: @{CHANNEL_USERNAME}\n"
            "• Dev: مصطفى ابن البصرة\n\n"
            "Choose a section below or send your message directly:"
        )

    return (
        "╔══════════════════════════════╗\n"
        "      ✦ بوت كايرو فورج المتكامل ✦\n"
        "╚══════════════════════════════╝\n"
        f"• الوضع الحالي: {mode_title}\n"
        f"• محرك الذكاء: {ai_state} (`{GEMINI_MODEL}`)\n"
        f"• المالك: {owner_line}\n"
        f"• القناة: @{CHANNEL_USERNAME}\n"
        "• المطور: مصطفى ابن البصرة\n\n"
        "اختر القسم من الأزرار بالأسفل أو أرسل رسالتك مباشرة:"
    )


def is_channel_member(user_id: int) -> bool:
    if not CHANNEL_USERNAME:
        return True
    if OWNER_ID and user_id == OWNER_ID:
        return True
    res = tg_call("getChatMember", {"chat_id": f"@{CHANNEL_USERNAME}", "user_id": user_id})
    if not res.get("ok"):
        # لا نمنع المستخدم إذا كانت القناة خاصة أو البوت ليس أدمن بعد، بل نسجل السبب
        return True
    status = res.get("result", {}).get("status", "")
    return status in ("creator", "administrator", "member", "restricted")


def call_gemini(user_id: int, prompt: str) -> str:
    if not GEMINI_API_KEY:
        return (
            "⚠️ مفتاح `GEMINI_API_KEY` غير مضبوط في متغيرات البيئة على FadeHost.\n"
            "أضفه ثم أعد تشغيل البوت."
        )

    mode_key = USER_MODES.get(user_id, "ai")
    lang = USER_LANG.get(user_id, "ar")
    history = USER_HISTORY.get(user_id, [])

    system_instruction = (
        f"You are KairoForge AI assistant developed by مصطفى ابن البصرة. "
        f"Current mode: {mode_key}. Respond in {'Arabic' if lang == 'ar' else 'English'}. "
        "Be clear, accurate, concise, and helpful."
    )

    contents = list(history[-6:])
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    seen_models = []
    for m in MODEL_FALLBACKS:
        if m and m not in seen_models:
            seen_models.append(m)

    last_err = "unknown error"
    for model_name in seen_models:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={GEMINI_API_KEY}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.6, "maxOutputTokens": 2048},
        }
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code == 200:
                data = r.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    text = "".join(p.get("text", "") for p in parts).strip()
                    if text:
                        history.append({"role": "user", "parts": [{"text": prompt}]})
                        history.append({"role": "model", "parts": [{"text": text}]})
                        cache_set(USER_HISTORY, user_id, history[-12:])
                        return text
                last_err = "empty response from Gemini"
            else:
                detail = r.text[:240]
                last_err = f"HTTP {r.status_code}: {detail}"
                log(f"Gemini error [{model_name}] -> {last_err}")
                if r.status_code in (400, 401, 403):
                    break
        except Exception as e:
            last_err = str(e)
            log(f"Gemini exception [{model_name}] -> {last_err}")

    return f"❌ تعذر الحصول على رد من Gemini حالياً.\nالسبب: `{last_err}`"


def handle_update(update: dict) -> None:
    if "callback_query" in update:
        cq = update["callback_query"]
        cq_id = cq.get("id")
        data = cq.get("data", "")
        msg = cq.get("message", {})
        chat_id = msg.get("chat", {}).get("id")
        msg_id = msg.get("message_id")
        if not chat_id:
            return

        if data.startswith("mode:"):
            mode_key = data.split(":", 1)[1]
            if mode_key in MODES:
                cache_set(USER_MODES, chat_id, mode_key)
                title, hint = MODES[mode_key]
                tg_call("answerCallbackQuery", {"callback_query_id": cq_id, "text": f"تم التفعيل: {title}"})
                tg_call(
                    "editMessageText",
                    {
                        "chat_id": chat_id,
                        "message_id": msg_id,
                        "text": f"{banner_text(chat_id)}\n\n✅ {hint}",
                        "reply_markup": main_keyboard(),
                    },
                )
        elif data == "toggle_lang":
            current = USER_LANG.get(chat_id, "ar")
            new_lang = "en" if current == "ar" else "ar"
            cache_set(USER_LANG, chat_id, new_lang)
            tg_call("answerCallbackQuery", {"callback_query_id": cq_id, "text": f"Language: {new_lang.upper()}"})
            tg_call(
                "editMessageText",
                {
                    "chat_id": chat_id,
                    "message_id": msg_id,
                    "text": banner_text(chat_id),
                    "reply_markup": main_keyboard(),
                },
            )
        elif data == "status":
            tg_call("answerCallbackQuery", {"callback_query_id": cq_id, "text": "النظام يعمل"})
            tg_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": (
                        "📊 *حالة البوت*\n"
                        f"• Port: `{PORT}`\n"
                        f"• Webhook: `{WEBHOOK_URL or 'غير مضبوط'}`\n"
                        f"• Gemini Key: `{'مضبوط' if GEMINI_API_KEY else 'مفقود'}`\n"
                        f"• Model: `{GEMINI_MODEL}`"
                    ),
                    "parse_mode": "Markdown",
                },
            )
        return

    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return

    chat_id = msg.get("chat", {}).get("id")
    user = msg.get("from", {})
    user_id = user.get("id", chat_id)
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return

    if text.startswith("/start") or text.startswith("/menu"):
        tg_call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": banner_text(chat_id),
                "reply_markup": main_keyboard(),
            },
        )
        return

    if text.startswith("/owner") or text.startswith("/about"):
        tg_call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": (
                    "👤 *معلومات المالك والنظام*\n"
                    f"• الحساب الشخصي: @{OWNER_USERNAME}\n"
                    f"• القناة: @{CHANNEL_USERNAME}\n"
                    "• المطور: مصطفى ابن البصرة"
                ),
                "parse_mode": "Markdown",
                "reply_markup": main_keyboard(),
            },
        )
        return

    if text.startswith("/clear"):
        USER_HISTORY.pop(user_id, None)
        tg_call("sendMessage", {"chat_id": chat_id, "text": "🧹 تم مسح سجل المحادثة."})
        return

    if not is_channel_member(user_id):
        tg_call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": f"⚠️ يرجى الاشتراك في القناة @{CHANNEL_USERNAME} أولاً ثم أعد المحاولة.",
                "reply_markup": main_keyboard(),
            },
        )
        return

    tg_call("sendChatAction", {"chat_id": chat_id, "action": "typing"})

    def worker():
        with AI_SEMAPHORE:
            reply = call_gemini(user_id, text)
        for i in range(0, len(reply), 3800):
            tg_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": reply[i : i + 3800],
                    "reply_markup": main_keyboard() if i == 0 else None,
                },
            )

    threading.Thread(target=worker, daemon=True).start()


def setup_webhook() -> None:
    if not WEBHOOK_URL:
        log("WEBHOOK_URL is not set; skipping automatic setWebhook.")
        return
    target = f"{WEBHOOK_URL}/webhook"
    payload = {"url": target, "allowed_updates": ["message", "callback_query"]}
    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET
    res = tg_call("setWebhook", payload)
    log(f"setWebhook -> {target} | result={res}")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/health"):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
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
            header_secret = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if header_secret != WEBHOOK_SECRET:
                self.send_response(403)
                self.end_headers()
                return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

        try:
            update = json.loads(body.decode("utf-8"))
            threading.Thread(target=handle_update, args=(update,), daemon=True).start()
        except Exception as e:
            log(f"Webhook JSON error: {e}")

    def log_message(self, format, *args):
        return


def main() -> None:
    log(f"Starting KairoForge Bot on 0.0.0.0:{PORT} | model={GEMINI_MODEL}")
    threading.Thread(target=setup_webhook, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
