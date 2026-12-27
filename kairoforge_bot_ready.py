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
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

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
        return {"ok": False, "error": str(e)}

    except Exception as e:
        log(f"TG unexpected exception on {method}: {e}")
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
                {"text": f"👤 الحساب الشخصي (@{OWNER_USERNAME})",
                 "url": f"https://t.me/{OWNER_USERNAME}"},
            ],
            [
                {"text": f"📢 القناة الرسمية (@{CHANNEL_USERNAME})",
                 "url": f"https://t.me/{CHANNEL_USERNAME}"},
            ],
        ]
    }


def banner_text(chat_id: int) -> str:
    with STATE_LOCK:
        lang = USER_LANG.get(chat_id, "ar")
        mode_key = USER_MODES.get(chat_id, "ai")

    mode_title, _ = MODES.get(mode_key, MODES["ai"])
    ai_state = "✅ متصل" if GEMINI_API_KEY else "❌ غير مضبوط"
    owner_line = f"@{OWNER_USERNAME}" + (
        f" | ID: {OWNER_ID}" if OWNER_ID else ""
    )

    if lang == "en":
        return (
            "╔══════════════════════════════╗\n"
            "      ✦ KAIROFORGE HQ BOT ✦\n"
            "╚══════════════════════════════╝\n"
            f"• Active Mode: {mode_title}\n"
            f"• AI Engine: {ai_state} ({GEMINI_MODEL})\n"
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
        f"• محرك الذكاء: {ai_state} ({GEMINI_MODEL})\n"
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

    res = tg_call(
        "getChatMember",
        {
            "chat_id": f"@{CHANNEL_USERNAME}",
            "user_id": user_id
        }
    )

    if not res.get("ok"):
        log(f"Membership check failed for user={user_id}: {res}")
        return False

    member = res.get("result", {})
    status = member.get("status", "")

    if status in ("creator", "administrator", "member"):
        return True

    if status == "restricted":
        return bool(member.get("is_member", False))

    return False


def _call_gemini(user_id: int, prompt: str) -> str:
    if not GEMINI_API_KEY:
        return (
            "⚠️ مفتاح GEMINI_API_KEY غير مضبوط في متغيرات البيئة على FadeHost.\n"
            "أضفه ثم أعد تشغيل البوت."
        )

    with STATE_LOCK:
        mode_key = USER_MODES.get(user_id, "ai")
        lang = USER_LANG.get(user_id, "ar")
        history = list(USER_HISTORY.get(user_id, []))

    system_instruction = (
        "You are KairoForge AI assistant developed by مصطفى ابن البصرة. "
        f"Current mode: {mode_key}. "
        f"Respond in {'Arabic' if lang == 'ar' else 'English'}. "
        "Be clear, accurate, concise, and helpful."
    )

    contents = history[-6:]
    contents.append({
        "role": "user",
        "parts": [{"text": prompt}]
    })

    seen_models = []
    for model in MODEL_FALLBACKS:
        if model and model not in seen_models:
            seen_models.append(model)

    last_err = "unknown error"

    for model_name in seen_models:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={GEMINI_API_KEY}"
        )

        payload = {
            "system_instruction": {
                "parts": [{"text": system_instruction}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.6,
                "maxOutputTokens": 2048
            },
        }

        try:
            r = requests.post(
                url,
                json=payload,
                timeout=45
            )

            if r.status_code == 200:
                try:
                    data = r.json()
                except ValueError:
                    last_err = "Invalid JSON response from Gemini"
                    continue

                candidates = data.get("candidates", [])

                if candidates:
                    parts = (
                        candidates[0]
                        .get("content", {})
                        .get("parts", [])
                    )

                    answer = "".join(
                        p.get("text", "")
                        for p in parts
                        if isinstance(p, dict)
                    ).strip()

                    if answer:
                        history.append({
                            "role": "user",
                            "parts": [{"text": prompt}]
                        })

                        history.append({
                            "role": "model",
                            "parts": [{"text": answer}]
                        })

                        with STATE_LOCK:
                            cache_set(
                                USER_HISTORY,
                                user_id,
                                history[-12:]
                            )

                        return answer

                    last_err = "empty response from Gemini"
                else:
                    last_err = data.get(
                        "error", {}
                    ).get("message", "No candidates returned by Gemini")

            else:
                detail = r.text[:240]
                last_err = f"HTTP {r.status_code}: {detail}"

                log(
                    f"Gemini error [{model_name}] -> {last_err}"
                )

                if r.status_code in (400, 401, 403):
                    break

        except requests.RequestException as e:
            last_err = str(e)
            log(f"Gemini connection error [{model_name}] -> {last_err}")

        except Exception as e:
            last_err = str(e)
            log(f"Gemini exception [{model_name}] -> {last_err}")

    return (
        "❌ تعذر الحصول على رد من Gemini حالياً.\n"
        f"السبب: {last_err}"
    )


def call_gemini(user_id: int, prompt: str) -> str:
    # منع تداخل طلبات المستخدم الواحد وضياع سجل المحادثة
    with get_user_lock(user_id):
        return _call_gemini(user_id, prompt)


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
            cq = update["callback_query"]
            cq_id = cq.get("id")
            data = cq.get("data", "")
            msg = cq.get("message", {})
            chat_id = msg.get("chat", {}).get("id")
            msg_id = msg.get("message_id")

            if not chat_id:
                if cq_id:
                    tg_call(
                        "answerCallbackQuery",
                        {"callback_query_id": cq_id}
                    )
                return

            if data.startswith("mode:"):
                mode_key = data.split(":", 1)[1]

                if mode_key in MODES:
                    with STATE_LOCK:
                        cache_set(USER_MODES, chat_id, mode_key)

                    title, hint = MODES[mode_key]

                    tg_call(
                        "answerCallbackQuery",
                        {
                            "callback_query_id": cq_id,
                            "text": f"تم التفعيل: {title}"
                        }
                    )

                    tg_call(
                        "editMessageText",
                        {
                            "chat_id": chat_id,
                            "message_id": msg_id,
                            "text": f"{banner_text(chat_id)}\n\n✅ {hint}",
                            "reply_markup": main_keyboard(),
                        },
                    )

                else:
                    tg_call(
                        "answerCallbackQuery",
                        {
                            "callback_query_id": cq_id,
                            "text": "القسم غير موجود"
                        }
                    )

            elif data == "toggle_lang":
                with STATE_LOCK:
                    current = USER_LANG.get(chat_id, "ar")
                    new_lang = "en" if current == "ar" else "ar"
                    cache_set(USER_LANG, chat_id, new_lang)

                tg_call(
                    "answerCallbackQuery",
                    {
                        "callback_query_id": cq_id,
                        "text": f"Language: {new_lang.upper()}"
                    }
                )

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
                tg_call(
                    "answerCallbackQuery",
                    {
                        "callback_query_id": cq_id,
                        "text": "النظام يعمل"
                    }
                )

                tg_call(
                    "sendMessage",
                    {
                        "chat_id": chat_id,
                        "text": (
                            "📊 حالة البوت\n"
                            f"• Port: {PORT}\n"
                            f"• Webhook: {WEBHOOK_URL or 'غير مضبوط'}\n"
                            f"• Gemini Key: "
                            f"{'مضبوط' if GEMINI_API_KEY else 'مفقود'}\n"
                            f"• Model: {GEMINI_MODEL}"
                        ),
                    },
                )

            else:
                if cq_id:
                    tg_call(
                        "answerCallbackQuery",
                        {"callback_query_id": cq_id}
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

        log(
            f"Incoming update_id={update_id} "
            f"chat={chat_id} text={text[:40]!r}"
        )

        command = text.split()[0].split("@")[0].lower()

        if command in ("/start", "/menu"):
            tg_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": banner_text(chat_id),
                    "reply_markup": main_keyboard(),
                },
            )
            return

        if command in ("/owner", "/about"):
            tg_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": (
                        "👤 معلومات المالك والنظام\n"
                        f"• الحساب الشخصي: @{OWNER_USERNAME}\n"
                        f"• القناة: @{CHANNEL_USERNAME}\n"
                        "• المطور: مصطفى ابن البصرة"
                    ),
                    "reply_markup": main_keyboard(),
                },
            )
            return

        if command == "/clear":
            with get_user_lock(user_id):
                with STATE_LOCK:
                    USER_HISTORY.pop(user_id, None)

            tg_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": "🧹 تم مسح سجل المحادثة."
                }
            )
            return

        if not is_channel_member(user_id):
            tg_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": (
                        f"⚠️ يرجى الاشتراك في القناة "
                        f"@{CHANNEL_USERNAME} أولاً ثم أعد المحاولة."
                    ),
                    "reply_markup": main_keyboard(),
                },
            )
            return

        tg_call(
            "sendChatAction",
            {
                "chat_id": chat_id,
                "action": "typing"
            }
        )

        def worker():
            try:
                with AI_SEMAPHORE:
                    reply = call_gemini(user_id, text)

                for i in range(0, len(reply), 3800):
                    chunk = reply[i:i + 3800]

                    payload = {
                        "chat_id": chat_id,
                        "text": chunk,
                    }

                    if i == 0:
                        payload["reply_markup"] = main_keyboard()

                    result = tg_call("sendMessage", payload)

                    if not result.get("ok"):
                        log(
                            f"Failed to send reply to chat={chat_id}: "
                            f"{result}"
                        )
                        break

            except Exception as e:
                log(
                    f"Worker exception chat={chat_id}: {e}"
                )

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

    except Exception as e:
        log(f"handle_update exception: {e}")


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
