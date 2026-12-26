import json
import os
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "kairoforge_secret").strip()
PORT = int(os.getenv("PORT", "8080"))
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "V65VV").lstrip("@").strip()
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "V6v5V").lstrip("@").strip()
MAX_CONCURRENT_AI = int(os.getenv("MAX_CONCURRENT_AI", "4"))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required")

API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"
AI_SEM = threading.Semaphore(max(1, MAX_CONCURRENT_AI))

USER_LANG = OrderedDict()
USER_MODE = OrderedDict()
USER_HISTORY = OrderedDict()
STORE_LOCK = threading.Lock()
TTL_SECONDS = 3600
MAX_ITEMS = 2000


def _lru_get(store: OrderedDict, key):
    now = time.time()
    with STORE_LOCK:
        item = store.get(key)
        if not item:
            return None
        val, exp = item
        if exp < now:
            store.pop(key, None)
            return None
        store.move_to_end(key)
        return val


def _lru_set(store: OrderedDict, key, val, ttl: int = TTL_SECONDS):
    now = time.time()
    with STORE_LOCK:
        store[key] = (val, now + ttl)
        store.move_to_end(key)
        while len(store) > MAX_ITEMS:
            store.popitem(last=False)


def tg_call(method: str, payload: dict):
    try:
        r = requests.post(f"{API_BASE}/{method}", json=payload, timeout=20)
        return r.json()
    except Exception as exc:
        print(f"[TG ERROR] {method}: {exc}", flush=True)
        return {"ok": False}


def send_message(chat_id: int, text: str, reply_markup: dict | None = None):
    payload = {
        "chat_id": chat_id,
        "text": text[:4096],
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_call("sendMessage", payload)


def answer_callback(callback_id: str, text: str = ""):
    return tg_call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})


def is_subscribed(user_id: int) -> bool:
    if not CHANNEL_USERNAME:
        return True
    res = tg_call("getChatMember", {"chat_id": f"@{CHANNEL_USERNAME}", "user_id": user_id})
    if not res.get("ok"):
        return False
    status = (res.get("result") or {}).get("status", "")
    return status in {"member", "administrator", "creator"}


def gate_markup(lang: str):
    join_txt = "اشترك في القناة أولاً" if lang == "ar" else "Join Channel First"
    check_txt = "تحقق من الاشتراك ✅" if lang == "ar" else "Verify Subscription ✅"
    return {
        "inline_keyboard": [
            [{"text": join_txt, "url": f"https://t.me/{CHANNEL_USERNAME}"}],
            [{"text": check_txt, "callback_data": "verify_sub"}],
        ]
    }


def lang_markup():
    return {
        "inline_keyboard": [
            [
                {"text": "🇮🇶 العربية", "callback_data": "lang_ar"},
                {"text": "🇬🇧 English", "callback_data": "lang_en"},
            ]
        ]
    }


def modes_markup(lang: str):
    if lang == "ar":
        return {
            "inline_keyboard": [
                [
                    {"text": "🧮 حل مسائل", "callback_data": "mode_math"},
                    {"text": "🔐 أدوات فك/أمان", "callback_data": "mode_decoder"},
                ],
                [
                    {"text": "💬 مساعد عام", "callback_data": "mode_chat"},
                    {"text": "🌐 تغيير اللغة", "callback_data": "pick_lang"},
                ],
            ]
        }
    return {
        "inline_keyboard": [
            [
                {"text": "🧮 Math Solver", "callback_data": "mode_math"},
                {"text": "🔐 Decoder / Safety", "callback_data": "mode_decoder"},
            ],
            [
                {"text": "💬 General AI", "callback_data": "mode_chat"},
                {"text": "🌐 Language", "callback_data": "pick_lang"},
            ],
        ]
    }


def ask_gemini(chat_id: int, prompt: str, lang: str, mode: str) -> str:
    if not GEMINI_API_KEY:
        return "GEMINI_API_KEY غير مضبوط على السيرفر." if lang == "ar" else "GEMINI_API_KEY is not configured."

    mode_hint = {
        "math": "Solve math clearly and concisely with final answer.",
        "decoder": "Explain encoding/decoding, ciphers, and defensive security concepts safely.",
        "chat": "Be helpful, direct, and concise.",
    }.get(mode, "Be helpful and concise.")

    history = _lru_get(USER_HISTORY, chat_id) or []
    contents = list(history[-6:])
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    system_text = (
        f"You are KairoForge (@KairoForgeBot), built by مصطفى • المطوّر الأسطورة (@{OWNER_USERNAME}). "
        f"Reply in {'Arabic' if lang == 'ar' else 'English'}. {mode_hint}"
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    body = {
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": contents,
    }

    with AI_SEM:
        try:
            r = requests.post(url, json=body, timeout=45)
            data = r.json()
            cands = data.get("candidates") or []
            parts = ((cands[0].get("content") or {}).get("parts")) if cands else []
            reply = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
            if not reply:
                return "تعذر الحصول على رد حالياً." if lang == "ar" else "No response returned."
            contents.append({"role": "model", "parts": [{"text": reply}]})
            _lru_set(USER_HISTORY, chat_id, contents[-10:])
            return reply
        except Exception as exc:
            print(f"[GEMINI ERROR] {exc}", flush=True)
            return "حدث خطأ أثناء الاتصال بـ Gemini." if lang == "ar" else "Gemini request failed."


def handle_update(upd: dict):
    if "callback_query" in upd:
        cq = upd["callback_query"]
        cq_id = cq["id"]
        data = cq.get("data", "")
        msg = cq.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        user_id = (cq.get("from") or {}).get("id")
        if not chat_id or not user_id:
            return

        lang = _lru_get(USER_LANG, chat_id) or "ar"
        if data == "lang_ar":
            _lru_set(USER_LANG, chat_id, "ar")
            answer_callback(cq_id, "تم اختيار العربية")
            send_message(chat_id, "اختر القسم المطلوب:", modes_markup("ar"))
            return
        if data == "lang_en":
            _lru_set(USER_LANG, chat_id, "en")
            answer_callback(cq_id, "English selected")
            send_message(chat_id, "Choose a mode:", modes_markup("en"))
            return
        if data == "pick_lang":
            answer_callback(cq_id)
            send_message(chat_id, "اختر اللغة / Choose language:", lang_markup())
            return
        if data == "verify_sub":
            if is_subscribed(user_id):
                answer_callback(cq_id, "تم التحقق ✅")
                send_message(chat_id, "أهلاً بك في KairoForge! اختر اللغة:", lang_markup())
            else:
                answer_callback(cq_id, "لم يتم العثور على اشتراك بعد")
                send_message(chat_id, f"اشترك أولاً في @{CHANNEL_USERNAME}", gate_markup(lang))
            return
        if data.startswith("mode_"):
            mode = data.replace("mode_", "", 1)
            _lru_set(USER_MODE, chat_id, mode)
            answer_callback(cq_id, "تم التفعيل")
            msg_txt = "تم تفعيل الوضع. أرسل سؤالك أو النص الآن." if lang == "ar" else "Mode enabled. Send your prompt now."
            send_message(chat_id, msg_txt)
            return
        return

    msg = upd.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    user_id = (msg.get("from") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not chat_id or not user_id or not text:
        return

    lang = _lru_get(USER_LANG, chat_id) or "ar"

    if not is_subscribed(user_id):
        gate_txt = (
            f"للاستخدام، اشترك أولاً في القناة: https://t.me/{CHANNEL_USERNAME}"
            if lang == "ar"
            else f"Please subscribe first: https://t.me/{CHANNEL_USERNAME}"
        )
        send_message(chat_id, gate_txt, gate_markup(lang))
        return

    if text == "/start":
        welcome = (
            f"أهلاً بك في KairoForge (@KairoForgeBot)\nالمطوّر: مصطفى • المطوّر الأسطورة (@{OWNER_USERNAME})\nاختر اللغة:"
            if lang == "ar"
            else f"Welcome to KairoForge (@KairoForgeBot)\nDev: @{OWNER_USERNAME}\nChoose language:"
        )
        send_message(chat_id, welcome, lang_markup())
        return

    if text == "/reset":
        with STORE_LOCK:
            USER_HISTORY.pop(chat_id, None)
        send_message(chat_id, "تم مسح الذاكرة المؤقتة." if lang == "ar" else "Session memory cleared.")
        return

    mode = _lru_get(USER_MODE, chat_id) or "chat"
    reply = ask_gemini(chat_id, text, lang, mode)
    send_message(chat_id, reply, modes_markup(lang))


class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"OK")
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        expected_path = f"/webhook/{WEBHOOK_SECRET}"
        if self.path != expected_path:
            self.send_response(403)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
        try:
            upd = json.loads(raw.decode("utf-8"))
            threading.Thread(target=handle_update, args=(upd,), daemon=True).start()
        except Exception as exc:
            print(f"[WEBHOOK PARSE ERROR] {exc}", flush=True)

    def log_message(self, fmt, *args):
        return


def setup_webhook_or_polling():
    if WEBHOOK_URL:
        target = f"{WEBHOOK_URL}/webhook/{WEBHOOK_SECRET}"
        res = tg_call("setWebhook", {"url": target})
        print(f"[WEBHOOK] set -> {target} | ok={res.get('ok')}", flush=True)
        server = ThreadingHTTPServer(("0.0.0.0", PORT), WebhookHandler)
        print(f"[SERVER] listening on 0.0.0.0:{PORT}", flush=True)
        server.serve_forever()
    else:
        tg_call("deleteWebhook", {})
        print("[POLLING] WEBHOOK_URL not set, starting getUpdates...", flush=True)
        offset = 0
        while True:
            res = tg_call("getUpdates", {"offset": offset, "timeout": 30})
            if res.get("ok"):
                for upd in res.get("result") or []:
                    offset = upd["update_id"] + 1
                    threading.Thread(target=handle_update, args=(upd,), daemon=True).start()
            else:
                time.sleep(3)


if __name__ == "__main__":
    setup_webhook_or_polling()
