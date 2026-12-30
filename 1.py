import os
import re
import html
import hmac
import json
import time
import socket
import hashlib
import sqlite3
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
import telebot
from telebot import types

# ==========================================
# CONFIG (এখানে আপনার BOT_TOKEN ও ADMIN_ID বসান)
# ==========================================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9069367687:AAGoneF8-bsluTywzEfbBLm3q_cvziKXRng")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "8721067568"))

DB_PATH = "smm_ton_fixed10.db"
AUTO_SYNC_INTERVAL = 180
AUTO_STATUS_INTERVAL = 150
SMS_WEBHOOK_PORT = int(os.environ.get("SERVER_PORT") or os.environ.get("PORT") or 8080)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
user_states = {}
balance_lock = threading.Lock()
BOT_USERNAME = ""
BOT_ID = 0

BLACKLIST_PLATFORMS = (
    "instagram", "facebook", "youtube", "tiktok", "twitter", "x.com",
    "spotify", "twitch", "linkedin", "snapchat", "pinterest", "discord",
    "threads", "reddit", "likee", "kwai", "soundcloud", "clubhouse",
)

DEFAULT_SETTINGS = {
    "panel_name": "TON SMM SERVICE",
    "btn_style": "success",
    "header_emoji_id": "",
    "header_emoji_fb": "",
    "maintenance_mode": "0",
    "force_join_channel": "",
    "force_join_link": "",
    "smm_api_url": "https://smmsanta.com/api/v2",
    "smm_api_key": "6a7b09610d82866bb744ee1a0e545860",
    "fixed_rate_1k_bdt": "10",
    "bdt_per_usd": "120",
    "kw_ton_earning": "ton,toncoin,notcoin,ton earning,telegram ton,ton server",
    "kw_cpm_ton": "cpm",
    "kw_high_cpm": "high cpm,high,vip,premium",
    "bkash_number": "017XXXXXXXX",
    "nagad_number": "018XXXXXXXX",
    "ton_wallet": "UQxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    "ton_bdt_rate": "660",
    "min_deposit_bdt": "50",
    "ref_percent": "5",
    "daily_bonus_bdt": "1",
    "sms_secret": "123456",
    "sms_channel_id": "0",
    "order_channel_id": "0",
    "channel_photo_id": "",
    "support_user": "@VPX_ZISAN_DEV",
}

ALL_CUSTOMIZABLE_BUTTONS = [
    "TON EARNING", "CPM TON", "HIGH CPM", "AUTO VIEW",
    "DEPOSIT", "MY ORDERS", "LIVE LEADERBOARD", "DAILY BONUS",
    "PROMO CODE", "SUPPORT", "Main Menu",
    "Add Channel / Group", "Set Views Per Post", "Select View Service",
    "Toggle ON / OFF", "Pause All AutoView", "Remove Channel",
    "bKash Auto", "Nagad Auto", "TON Coin Auto", "Transfer Balance",
    "Check TON Payment Now", "Deposit History",
    "50 Views", "100 Views", "200 Views", "500 Views",
    "1000 Views", "2000 Views", "5000 Views", "10000 Views",
    "AV: TON EARNING", "AV: CPM TON", "AV: HIGH CPM",
    "User Lookup", "Ban / Unban User", "Add Balance", "Cut Balance",
    "Button Emojis", "Header Emoji", "Manage Bot Admins", "Pending Deposits",
    "Sync Services", "API Bal & Stats", "Create Promo", "Daily Bonus Setup",
    "Force Join Setup", "Maintenance Mode", "Order Channel", "Channel Photo",
    "Change API", "Price & Keywords", "Payment Setup", "Button Color",
    "Backup DB", "Broadcast", "Admin Panel",
]

ALL_NAV_KEYS = set(ALL_CUSTOMIZABLE_BUTTONS) | {
    "Color: Full Green", "Color: Royal Blue", "Color: Ruby Red",
}


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# ==========================================
# DATABASE SETUP
# ==========================================
def get_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15)


def init_db():
    with get_conn() as conn:
        c = conn.cursor()
        try:
            c.execute("PRAGMA journal_mode=WAL;")
        except Exception:
            pass

        c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("""
            CREATE TABLE IF NOT EXISTS button_emojis (
                btn_key TEXT PRIMARY KEY,
                emoji_id TEXT DEFAULT '',
                fallback_emoji TEXT DEFAULT ''
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance REAL DEFAULT 0.0,
                ref_earnings REAL DEFAULT 0.0,
                referred_by INTEGER DEFAULT 0,
                last_active INTEGER DEFAULT 0,
                total_spent REAL DEFAULT 0.0,
                total_views INTEGER DEFAULT 0,
                banned INTEGER DEFAULT 0,
                ban_reason TEXT DEFAULT '',
                last_daily_claim INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for alter_sql in (
            "ALTER TABLE users ADD COLUMN last_active INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN total_spent REAL DEFAULT 0.0",
            "ALTER TABLE users ADD COLUMN total_views INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN banned INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN ban_reason TEXT DEFAULT ''",
            "ALTER TABLE users ADD COLUMN last_daily_claim INTEGER DEFAULT 0",
        ):
            try:
                c.execute(alter_sql)
            except Exception:
                pass

        c.execute("""
            CREATE TABLE IF NOT EXISTS bot_admins (
                user_id INTEGER PRIMARY KEY,
                added_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS services (
                service_id INTEGER PRIMARY KEY,
                name TEXT,
                category TEXT,
                bucket TEXT,
                rate_bdt REAL,
                api_rate REAL DEFAULT 0.0,
                min_qty INTEGER,
                max_qty INTEGER
            )
        """)
        try:
            c.execute("ALTER TABLE services ADD COLUMN api_rate REAL DEFAULT 0.0")
        except Exception:
            pass

        c.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                api_order_id INTEGER,
                service_id INTEGER,
                service_name TEXT,
                bucket TEXT,
                link TEXT,
                quantity INTEGER,
                charge_bdt REAL,
                status TEXT DEFAULT 'Processing',
                is_auto INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            c.execute("ALTER TABLE orders ADD COLUMN is_auto INTEGER DEFAULT 0")
        except Exception:
            pass

        c.execute("""
            CREATE TABLE IF NOT EXISTS auto_views (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                chat_id INTEGER UNIQUE,
                chat_title TEXT,
                chat_username TEXT,
                chat_type TEXT,
                bucket TEXT DEFAULT 'ton_earning',
                views_per_post INTEGER DEFAULT 100,
                enabled INTEGER DEFAULT 1,
                total_posts INTEGER DEFAULT 0,
                total_views_sent INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS promo_codes (
                code TEXT PRIMARY KEY,
                amount_bdt REAL,
                max_uses INTEGER,
                used_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS promo_uses (
                code TEXT,
                user_id INTEGER,
                used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (code, user_id)
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS incoming_sms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                method TEXT,
                trx_id TEXT UNIQUE,
                amount REAL,
                raw_text TEXT,
                used INTEGER DEFAULT 0,
                used_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS deposits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                method TEXT,
                trx_id TEXT UNIQUE,
                amount_bdt REAL,
                status TEXT DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        conn.commit()


def get_setting(key):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = c.fetchone()
    return row[0] if row else DEFAULT_SETTINGS.get(key, "")


def set_setting(key, value):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()


# ==========================================
# PREMIUM EMOJI HELPERS (NORMAL + PREMIUM BOT)
# ==========================================
def get_button_emoji(btn_key):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT emoji_id, fallback_emoji FROM button_emojis WHERE btn_key = ?", (btn_key,))
        row = c.fetchone()
    if row and (row[0] or row[1]):
        return row[0] or "", row[1] or ""
    return None


def set_button_emoji(btn_key, emoji_id, fallback_emoji):
    with get_conn() as conn:
        c = conn.cursor()
        if not emoji_id and not fallback_emoji:
            c.execute("DELETE FROM button_emojis WHERE btn_key = ?", (btn_key,))
        else:
            c.execute(
                "INSERT OR REPLACE INTO button_emojis (btn_key, emoji_id, fallback_emoji) VALUES (?, ?, ?)",
                (btn_key, emoji_id or "", fallback_emoji or ""),
            )
        conn.commit()


def clear_all_button_emojis():
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM button_emojis")
        conn.commit()


def get_all_button_emoji_keys():
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT btn_key, emoji_id, fallback_emoji FROM button_emojis")
        return {r[0]: (r[1], r[2]) for r in c.fetchall()}


def extract_custom_emoji_from_message(message):
    text = message.text or ""
    entities = message.entities or []
    if entities and text:
        utf16 = text.encode("utf-16-le")
        for ent in entities:
            if ent.type == "custom_emoji" and getattr(ent, "custom_emoji_id", None):
                start_b = ent.offset * 2
                end_b = (ent.offset + ent.length) * 2
                fb = utf16[start_b:end_b].decode("utf-16-le", errors="ignore")
                return str(ent.custom_emoji_id), (fb or "⭐")
    return None, None


def entities_to_html(text, entities):
    if not text:
        return ""
    if not entities:
        return html.escape(text)
    utf16 = text.encode("utf-16-le")
    custom_ents = [e for e in entities if e.type == "custom_emoji" and getattr(e, "custom_emoji_id", None)]
    if not custom_ents:
        return html.escape(text)

    custom_ents.sort(key=lambda e: e.offset)
    out = []
    pos = 0
    for ent in custom_ents:
        s_b = ent.offset * 2
        e_b = (ent.offset + ent.length) * 2
        if s_b > pos:
            out.append(html.escape(utf16[pos:s_b].decode("utf-16-le", errors="ignore")))
        fb = utf16[s_b:e_b].decode("utf-16-le", errors="ignore") or "⭐"
        out.append(f'<tg-emoji emoji-id="{ent.custom_emoji_id}">{html.escape(fb)}</tg-emoji>')
        pos = e_b
    if pos < len(utf16):
        out.append(html.escape(utf16[pos:].decode("utf-16-le", errors="ignore")))
    return "".join(out)


def format_header_emoji():
    eid = get_setting("header_emoji_id").strip()
    fb = get_setting("header_emoji_fb").strip()
    if eid:
        return f'<tg-emoji emoji-id="{eid}">{html.escape(fb or "⭐")}</tg-emoji> '
    if fb:
        return f"{html.escape(fb)} "
    return ""


def resolve_btn_key(text):
    if text in ALL_NAV_KEYS:
        return text
    for key in sorted(ALL_NAV_KEYS, key=len, reverse=True):
        if text.endswith(" " + key) or text.endswith(key):
            prefix = text[: len(text) - len(key)].strip()
            if prefix and len(prefix) <= 12:
                return key
    return text


def box(title, body):
    h_em = format_header_emoji()
    return (
        f"{h_em}<b>{title}</b>\n"
        f"────────────────────────\n"
        f"{body}\n"
        f"────────────────────────\n"
        f"<i>{get_setting('panel_name')}</i>"
    )


def is_bot_staff(user_id):
    if user_id == ADMIN_ID:
        return True
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT 1 FROM bot_admins WHERE user_id = ?", (user_id,))
        return c.fetchone() is not None


def is_user_banned(user_id):
    if user_id == ADMIN_ID:
        return False, ""
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT banned, ban_reason FROM users WHERE user_id = ?", (user_id,))
        row = c.fetchone()
    if row and int(row[0] or 0) == 1:
        return True, (row[1] or "Violation of rules")
    return False, ""


def ensure_user(user_id, username="", first_name="User", ref_by=0):
    is_new = False
    total_users = 0
    valid_ref = ref_by if (ref_by and ref_by != user_id) else 0
    safe_name = html.escape(first_name or "User")
    now_ts = int(time.time())

    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        if not c.fetchone():
            is_new = True
            c.execute(
                "INSERT INTO users (user_id, username, first_name, balance, ref_earnings, referred_by, last_active) VALUES (?, ?, ?, 0.0, 0.0, ?, ?)",
                (user_id, username or "", safe_name, valid_ref, now_ts),
            )
            conn.commit()
            c.execute("SELECT COUNT(*) FROM users")
            total_users = c.fetchone()[0]
        else:
            c.execute(
                "UPDATE users SET last_active = ?, username = COALESCE(NULLIF(?, ''), username), first_name = COALESCE(NULLIF(?, ''), first_name) WHERE user_id = ?",
                (now_ts, username or "", safe_name, user_id),
            )
            conn.commit()

    if is_new and user_id != ADMIN_ID:
        uname = f"@{html.escape(username)}" if username else "No Username"
        ref_txt = f"<code>{valid_ref}</code>" if valid_ref else "Direct"
        try:
            bot.send_message(
                ADMIN_ID,
                box(
                    "NEW USER JOINED",
                    f"Name: <b>{safe_name}</b>\n"
                    f"Username: {uname}\n"
                    f"Telegram ID: <code>{user_id}</code>\n"
                    f"Referred By: {ref_txt}\n"
                    f"Total Bot Users: <b>{total_users}</b>",
                ),
            )
        except Exception:
            pass


def touch_user_active(user_id):
    try:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE users SET last_active = ? WHERE user_id = ?", (int(time.time()), user_id))
            conn.commit()
    except Exception:
        pass


def get_user_data(user_id):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT balance, ref_earnings, referred_by, total_spent, total_views, banned, ban_reason, last_daily_claim "
            "FROM users WHERE user_id = ?",
            (user_id,),
        )
        row = c.fetchone()
    if not row:
        return {
            "balance": 0.0, "ref_earnings": 0.0, "referred_by": 0,
            "total_spent": 0.0, "total_views": 0, "banned": 0,
            "ban_reason": "", "last_daily_claim": 0,
        }
    return {
        "balance": float(row[0] or 0),
        "ref_earnings": float(row[1] or 0),
        "referred_by": int(row[2] or 0),
        "total_spent": float(row[3] or 0),
        "total_views": int(row[4] or 0),
        "banned": int(row[5] or 0),
        "ban_reason": row[6] or "",
        "last_daily_claim": int(row[7] or 0),
    }


def update_balance(user_id, amount_bdt):
    with balance_lock:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE users SET balance = MAX(0.0, balance + ?) WHERE user_id = ?", (amount_bdt, user_id))
            conn.commit()


def try_deduct_for_order(user_id, charge_bdt, views_qty):
    with balance_lock:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "UPDATE users SET balance = balance - ?, total_spent = total_spent + ?, total_views = total_views + ? "
                "WHERE user_id = ? AND balance >= ? AND banned = 0",
                (charge_bdt, charge_bdt, views_qty, user_id, charge_bdt),
            )
            conn.commit()
            return c.rowcount > 0


def refund_order_deduction(user_id, charge_bdt, views_qty):
    with balance_lock:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "UPDATE users SET balance = balance + ?, total_spent = MAX(0, total_spent - ?), total_views = MAX(0, total_views - ?) "
                "WHERE user_id = ?",
                (charge_bdt, charge_bdt, views_qty, user_id),
            )
            conn.commit()


# ==========================================
# COLORED + PREMIUM EMOJI BUTTON SENDER
# ==========================================
def _prepare_rows(rows, keep_style=True, keep_emoji_id=True, use_fb_text=False):
    out = []
    for row in rows:
        new_row = []
        for b in row:
            nb = {}
            fb = b.get("_fb", "")
            txt = b["text"]
            has_eid = bool(b.get("icon_custom_emoji_id"))
            if use_fb_text and fb:
                txt = f"{fb} {txt}"
            elif not has_eid and fb:
                txt = f"{fb} {txt}"
            nb["text"] = txt
            for k, v in b.items():
                if k in ("text", "_fb"):
                    continue
                if k == "style" and not keep_style:
                    continue
                if k == "icon_custom_emoji_id" and not keep_emoji_id:
                    continue
                nb[k] = v
            new_row.append(nb)
        out.append(new_row)
    return out


def send_styled(chat_id, text, keyboard_rows=None, inline_rows=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    attempts = [
        (True, True, False),
        (True, False, True),
        (False, False, True),
    ]
    for keep_style, keep_eid, use_fb in attempts:
        payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if keyboard_rows is not None:
            payload["reply_markup"] = {
                "keyboard": _prepare_rows(keyboard_rows, keep_style, keep_eid, use_fb),
                "resize_keyboard": True,
            }
        elif inline_rows is not None:
            payload["reply_markup"] = {
                "inline_keyboard": _prepare_rows(inline_rows, keep_style, keep_eid, use_fb),
            }
        try:
            r = requests.post(url, json=payload, timeout=15).json()
            if r.get("ok"):
                return r
        except Exception:
            pass
    return None


def edit_styled(chat_id, message_id, text, inline_rows=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/editMessageText"
    attempts = [
        (True, True, False),
        (True, False, True),
        (False, False, True),
    ]
    for keep_style, keep_eid, use_fb in attempts:
        payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}
        if inline_rows is not None:
            payload["reply_markup"] = {
                "inline_keyboard": _prepare_rows(inline_rows, keep_style, keep_eid, use_fb),
            }
        try:
            r = requests.post(url, json=payload, timeout=15).json()
            if r.get("ok"):
                return r
        except Exception:
            pass
    return None


def send_channel_post(chat_id, text):
    photo_id = get_setting("channel_photo_id").strip()
    if photo_id:
        try:
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
            r = requests.post(
                url,
                json={"chat_id": chat_id, "photo": photo_id, "caption": text, "parse_mode": "HTML"},
                timeout=15,
            ).json()
            if r.get("ok"):
                return r
        except Exception:
            pass
    return send_styled(chat_id, text)


def show_loading_bar(chat_id, title="PROCESSING"):
    try:
        bot.send_chat_action(chat_id, "typing")
        msg = bot.send_message(chat_id, f"<b>{title}</b>\n[■■□□□□□□□□] 20%")
        steps = [
            f"<b>{title}</b>\n[■■■■■□□□□□] 50%",
            f"<b>{title}</b>\n[■■■■■■■■□□] 80%",
            f"<b>{title}</b>\n[■■■■■■■■■■] 100%",
        ]
        for s in steps:
            time.sleep(0.35)
            try:
                bot.edit_message_text(s, chat_id, msg.message_id)
            except Exception:
                pass
        time.sleep(0.2)
        try:
            bot.delete_message(chat_id, msg.message_id)
        except Exception:
            pass
    except Exception:
        pass


def btn(label, style=None):
    st = style or get_setting("btn_style") or "success"
    b = {"text": label, "style": st}
    em = get_button_emoji(label)
    if em:
        eid, fb = em
        if eid:
            b["icon_custom_emoji_id"] = eid
        if fb:
            b["_fb"] = fb
    return b


def main_menu_rows():
    return [
        [btn("TON EARNING"), btn("CPM TON")],
        [btn("HIGH CPM"), btn("AUTO VIEW")],
        [btn("DEPOSIT"), btn("MY ORDERS")],
        [btn("LIVE LEADERBOARD"), btn("DAILY BONUS")],
        [btn("PROMO CODE"), btn("SUPPORT")],
    ]


def auto_view_menu_rows():
    return [
        [btn("Add Channel / Group"), btn("Set Views Per Post")],
        [btn("Select View Service"), btn("Toggle ON / OFF")],
        [btn("Pause All AutoView"), btn("Remove Channel")],
        [btn("Main Menu")],
    ]


def auto_view_qty_rows():
    return [
        [btn("50 Views"), btn("100 Views"), btn("200 Views")],
        [btn("500 Views"), btn("1000 Views"), btn("2000 Views")],
        [btn("5000 Views"), btn("10000 Views"), btn("AUTO VIEW")],
    ]


def auto_view_bucket_rows():
    return [
        [btn("AV: TON EARNING"), btn("AV: CPM TON")],
        [btn("AV: HIGH CPM"), btn("AUTO VIEW")],
    ]


def deposit_menu_rows():
    return [
        [btn("bKash Auto"), btn("Nagad Auto")],
        [btn("TON Coin Auto"), btn("Transfer Balance")],
        [btn("Deposit History"), btn("Main Menu")],
    ]


def ton_verify_rows():
    return [
        [btn("Check TON Payment Now")],
        [btn("Main Menu")],
    ]


def admin_menu_rows():
    return [
        [btn("User Lookup"), btn("Ban / Unban User")],
        [btn("Add Balance"), btn("Cut Balance")],
        [btn("Button Emojis"), btn("Header Emoji")],
        [btn("Manage Bot Admins"), btn("Pending Deposits")],
        [btn("Sync Services"), btn("API Bal & Stats")],
        [btn("Create Promo"), btn("Daily Bonus Setup")],
        [btn("Force Join Setup"), btn("Maintenance Mode")],
        [btn("Order Channel"), btn("Channel Photo")],
        [btn("Change API"), btn("Price & Keywords")],
        [btn("Payment Setup"), btn("Button Color")],
        [btn("Backup DB"), btn("Broadcast")],
        [btn("Main Menu")],
    ]


def color_menu_rows():
    return [
        [btn("Color: Full Green", "success"), btn("Color: Royal Blue", "primary")],
        [btn("Color: Ruby Red", "danger"), btn("Admin Panel")],
    ]


def cancel_rows():
    return [[btn("Main Menu")]]


def qty_menu_rows(min_q, max_q):
    presets = [q for q in (min_q, 100, 500, 1000, 2000, 5000, 10000) if min_q <= q <= max_q]
    unique_presets = []
    for q in presets:
        if q not in unique_presets:
            unique_presets.append(q)
    rows = []
    row = []
    for q in unique_presets[:6]:
        row.append(btn(str(q)))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([btn("Main Menu")])
    return rows


def build_button_emoji_picker_inline():
    saved = get_all_button_emoji_keys()
    rows = []
    row = []
    for idx, bname in enumerate(ALL_CUSTOMIZABLE_BUTTONS):
        mark = "✅" if bname in saved else "➕"
        item = {"text": f"{mark} {bname}", "callback_data": f"be_pick_{idx}", "style": "success" if bname in saved else "primary"}
        if bname in saved and saved[bname][0]:
            item["icon_custom_emoji_id"] = saved[bname][0]
        if bname in saved and saved[bname][1]:
            item["_fb"] = saved[bname][1]
        row.append(item)
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([{"text": "Clear All Button Emojis", "callback_data": "be_clear_all", "style": "danger"}])
    return rows


# ==========================================
# FORCE JOIN & MAINTENANCE CHECK
# ==========================================
def check_force_join(uid):
    if is_bot_staff(uid):
        return True, None, None
    ch = get_setting("force_join_channel").strip()
    if not ch:
        return True, None, None
    try:
        target = int(ch) if re.match(r"^-?\d+$", ch) else ch
        member = bot.get_chat_member(target, uid)
        if member.status in ("left", "kicked"):
            link = get_setting("force_join_link").strip()
            if not link and str(ch).startswith("@"):
                link = f"https://t.me/{ch.lstrip('@')}"
            return False, ch, link
    except Exception:
        return True, None, None
    return True, None, None


def send_force_join_prompt(chat_id, ch, link):
    inlines = []
    if link:
        inlines.append([{"text": "Join Required Channel", "url": link, "style": "primary"}])
    inlines.append([{"text": "Joined - Verify Now", "callback_data": "verify_fjoin", "style": "success"}])
    send_styled(
        chat_id,
        box(
            "CHANNEL JOIN REQUIRED",
            f"বট ব্যবহার করার আগে আমাদের অফিসিয়াল চ্যানেলে জয়েন করুন:\n"
            f"Channel: <b>{html.escape(str(ch))}</b>\n\n"
            f"জয়েন করার পর নিচের <b>Joined - Verify Now</b> বাটনে ক্লিক করুন।",
        ),
        inline_rows=inlines,
    )


# ==========================================
# AUTO-DETECT CHEAPEST TELEGRAM TON SERVICE & AUTO REFUND
# ==========================================
def smm_api_request(payload):
    url = get_setting("smm_api_url")
    payload["key"] = get_setting("smm_api_key")
    try:
        resp = requests.post(url, data=payload, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


def is_strict_telegram_ton(text_lower):
    if any(bad in text_lower for bad in BLACKLIST_PLATFORMS):
        return False
    kw_ton = [k.strip().lower() for k in get_setting("kw_ton_earning").split(",") if k.strip()]
    has_ton_word = bool(re.search(r"\bton\b|toncoin|notcoin|ton\s*earning|cpm\s*ton|telegram\s*ton", text_lower))
    has_custom_kw = any(re.search(rf"\b{re.escape(k)}\b", text_lower) for k in kw_ton)
    return has_ton_word or has_custom_kw


def detect_ton_bucket(text_lower):
    if not is_strict_telegram_ton(text_lower):
        return None
    kw_high = [k.strip().lower() for k in get_setting("kw_high_cpm").split(",") if k.strip()]
    kw_cpm = [k.strip().lower() for k in get_setting("kw_cpm_ton").split(",") if k.strip()]
    if any(k in text_lower for k in kw_high):
        return "high_cpm"
    if any(k in text_lower for k in kw_cpm):
        return "cpm_ton"
    return "ton_earning"


def sync_services_from_api():
    data = smm_api_request({"action": "services"})
    if isinstance(data, dict) and "error" in data:
        return False, data["error"]
    if not isinstance(data, list):
        return False, "Invalid API response."

    fixed_1k = round(float(get_setting("fixed_rate_1k_bdt") or 10.0), 2)
    ton_candidates = {"ton_earning": [], "cpm_ton": [], "high_cpm": []}
    all_ton = []

    for srv in data:
        text_lower = f"{srv.get('name', '')} {srv.get('category', '')}".lower()
        bucket = detect_ton_bucket(text_lower)
        if not bucket:
            continue
        try:
            api_rate = float(srv["rate"])
            if api_rate <= 0:
                continue
            item = {
                "sid": int(srv["service"]),
                "name": str(srv["name"]),
                "cat": str(srv.get("category", "Telegram TON")),
                "bucket": bucket,
                "api_rate": api_rate,
                "min": int(srv.get("min", 10)),
                "max": int(srv.get("max", 100000)),
            }
            ton_candidates[bucket].append(item)
            all_ton.append(item)
        except Exception:
            continue

    if not all_ton:
        return False, "No Telegram TON service found on server!"

    cheapest_overall = min(all_ton, key=lambda x: x["api_rate"])
    selected_rows = []
    for bkt in ("ton_earning", "cpm_ton", "high_cpm"):
        pool = ton_candidates[bkt]
        pick = min(pool, key=lambda x: x["api_rate"]) if pool else cheapest_overall
        selected_rows.append((bkt, pick))

    with get_conn() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM services")
        for bkt, pick in selected_rows:
            c.execute("""
                INSERT OR REPLACE INTO services (service_id, name, category, bucket, rate_bdt, api_rate, min_qty, max_qty)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (pick["sid"], pick["name"], pick["cat"], bkt, fixed_1k, pick["api_rate"], pick["min"], pick["max"]))
        conn.commit()

    return True, (
        f"Cheapest TON Auto-Detected!\n"
        f"Name: <b>{html.escape(cheapest_overall['name'])}</b>\n"
        f"Server ID: <code>{cheapest_overall['sid']}</code>\n"
        f"Server Rate: <b>{cheapest_overall['api_rate']}</b> / 1K\n"
        f"Bot Price: <b>{fixed_1k:.0f} BDT / 1K</b>"
    )


def auto_sync_worker():
    while True:
        try:
            sync_services_from_api()
        except Exception:
            pass
        time.sleep(AUTO_SYNC_INTERVAL)


def auto_status_worker():
    while True:
        time.sleep(AUTO_STATUS_INTERVAL)
        try:
            with get_conn() as conn:
                c = conn.cursor()
                c.execute(
                    "SELECT id, user_id, api_order_id, quantity, charge_bdt, status FROM orders "
                    "WHERE status IN ('Processing', 'Pending', 'In progress', 'In Progress') "
                    "ORDER BY id DESC LIMIT 20"
                )
                pending_orders = c.fetchall()

            for row_id, uid, api_oid, qty, chg_bdt, old_st in pending_orders:
                resp = smm_api_request({"action": "status", "order": api_oid})
                if not isinstance(resp, dict) or "status" not in resp:
                    continue
                new_st = str(resp["status"]).strip()
                if not new_st or new_st == old_st:
                    continue

                low_st = new_st.lower()
                if low_st in ("canceled", "cancelled", "refunded"):
                    with get_conn() as conn:
                        c = conn.cursor()
                        c.execute(
                            "UPDATE orders SET status = 'Canceled (Refunded)' WHERE id = ? AND status NOT LIKE '%Refunded%'",
                            (row_id,),
                        )
                        updated = c.rowcount > 0
                        conn.commit()
                    if updated:
                        refund_order_deduction(uid, float(chg_bdt), int(qty))
                        try:
                            bot.send_message(
                                uid,
                                box(
                                    "ORDER AUTO-REFUNDED",
                                    f"Order ID: <b>#{api_oid}</b>\n"
                                    f"Status: <b>{html.escape(new_st)}</b>\n"
                                    f"Refunded: <b>+{float(chg_bdt):.2f} BDT</b>\n"
                                    f"Balance: <b>{get_user_data(uid)['balance']:.2f} BDT</b>",
                                ),
                            )
                        except Exception:
                            pass
                else:
                    with get_conn() as conn:
                        c = conn.cursor()
                        c.execute("UPDATE orders SET status = ? WHERE id = ?", (new_st, row_id))
                        conn.commit()
        except Exception:
            pass


def get_service_for_bucket(bucket):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT service_id, name, rate_bdt, min_qty, max_qty FROM services WHERE bucket = ? ORDER BY api_rate ASC LIMIT 1",
            (bucket,),
        )
        row = c.fetchone()
        if not row:
            c.execute("SELECT service_id, name, rate_bdt, min_qty, max_qty FROM services ORDER BY api_rate ASC LIMIT 1")
            row = c.fetchone()
    if not row:
        return None
    return {
        "sid": int(row[0]),
        "name": row[1],
        "rate_bdt": float(row[2]),
        "min": int(row[3]),
        "max": int(row[4]),
    }


# ==========================================
# AUTO VIEW HELPERS & ADMIN VERIFICATION
# ==========================================
def is_bot_admin(chat_id):
    if not BOT_ID:
        return False
    try:
        member = bot.get_chat_member(chat_id, BOT_ID)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


def is_user_chat_admin(chat_id, user_id):
    if is_bot_staff(user_id):
        return True
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return None


def get_user_auto_views(user_id):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT id, chat_id, chat_title, chat_username, chat_type, bucket, views_per_post, enabled, total_posts, total_views_sent "
            "FROM auto_views WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        )
        return c.fetchall()


def build_post_link(chat, message_id):
    uname = getattr(chat, "username", None)
    if uname:
        return f"https://t.me/{uname}/{message_id}"
    cid_str = str(chat.id)
    if cid_str.startswith("-100"):
        return f"https://t.me/c/{cid_str[4:]}/{message_id}"
    return None


def show_auto_view_dashboard(chat_id, uid):
    rows = get_user_auto_views(uid)
    u = get_user_data(uid)
    rate_1k = float(get_setting("fixed_rate_1k_bdt") or 10)

    if not rows:
        body = (
            f"Available Balance: <b>{u['balance']:.2f} BDT</b>\n"
            f"Rate: <b>{rate_1k:.0f} BDT / 1K Views</b>\n\n"
            f"কোনো Channel বা Group এখনো যুক্ত করা হয়নি।\n\n"
            f"<b>যে কেউ বটকে Admin দিয়ে চালাতে পারবেন:</b>\n"
            f"1. বটকে আপনার Channel/Supergroup-এ <b>Admin</b> বানান।\n"
            f"2. সাথে সাথে বট আপনাকে 1-Click সেটআপ মেসেজ পাঠাবে (অথবা <b>Add Channel / Group</b> চাপুন)।\n"
            f"3. কতগুলো ভিউ নিবেন তা ক্লিক করে সেট করুন।\n"
            f"<i>(বট Admin না থাকলে কোনো ভিউ দেওয়া হবে না!)</i>"
        )
    else:
        lines = []
        for aid, cid, title, uname, ctype, bucket, views_qty, enabled, t_posts, t_views in rows:
            st_lbl = "ON" if enabled else "OFF (Paused)"
            cost_post = (rate_1k / 1000.0) * views_qty
            tag = f"@{uname}" if uname else f"<code>{cid}</code>"
            b_lbl = bucket.replace("_", " ").upper()
            lines.append(
                f"• <b>{html.escape(title or 'Chat')}</b> ({tag})\n"
                f"  Status: <b>{st_lbl}</b> | Views/Post: <b>{views_qty}</b> ({cost_post:.2f} BDT)\n"
                f"  Service: <b>{b_lbl}</b> | Sent: <b>{t_posts} posts / {t_views} views</b>"
            )
        body = (
            f"Available Balance: <b>{u['balance']:.2f} BDT</b>\n\n"
            + "\n\n".join(lines)
            + "\n\n<i>নতুন পোস্ট হলেই অটোমেটিক ব্যালেন্স কেটে ভিউ অর্ডার হবে!</i>"
        )

    send_styled(chat_id, box("AUTO VIEW MANAGER", body), keyboard_rows=auto_view_menu_rows())


def process_auto_view_post(message):
    if get_setting("maintenance_mode") == "1":
        return
    chat = message.chat
    chat_id = chat.id

    with get_conn() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT id, user_id, chat_title, bucket, views_per_post, enabled FROM auto_views WHERE chat_id = ?",
            (chat_id,),
        )
        row = c.fetchone()

    if not row:
        return

    av_id, owner_uid, title, bucket, views_qty, enabled = row
    if not enabled:
        return

    banned, _ = is_user_banned(owner_uid)
    if banned:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE auto_views SET enabled = 0 WHERE id = ?", (av_id,))
            conn.commit()
        return

    if not is_bot_admin(chat_id):
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE auto_views SET enabled = 0 WHERE id = ?", (av_id,))
            conn.commit()
        try:
            send_styled(
                owner_uid,
                box(
                    "AUTO VIEW STOPPED (NO ADMIN)",
                    f"<b>{html.escape(title or str(chat_id))}</b>-এ বট Admin নয়!\n"
                    f"বটকে Admin না দিলে Auto View দেওয়া হবে না।\n"
                    f"বটকে আবার Admin করে <b>AUTO VIEW -> Toggle ON / OFF</b> চালু করুন।",
                ),
                keyboard_rows=main_menu_rows(),
            )
        except Exception:
            pass
        return

    post_link = build_post_link(chat, message.message_id)
    if not post_link:
        return

    srv = get_service_for_bucket(bucket)
    if not srv:
        return

    qty = max(srv["min"], min(srv["max"], int(views_qty)))
    charge_bdt = round((srv["rate_bdt"] / 1000.0) * qty, 2)

    if not try_deduct_for_order(owner_uid, charge_bdt, qty):
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE auto_views SET enabled = 0 WHERE id = ?", (av_id,))
            conn.commit()
        u_bal = get_user_data(owner_uid)["balance"]
        try:
            send_styled(
                owner_uid,
                box(
                    "AUTO VIEW PAUSED (LOW BALANCE)",
                    f"Channel/Group: <b>{html.escape(title or str(chat_id))}</b>\n"
                    f"প্রয়োজন: <b>{charge_bdt:.2f} BDT</b>\n"
                    f"আপনার ব্যালেন্স: <b>{u_bal:.2f} BDT</b>\n\n"
                    f"ব্যালেন্স কম থাকায় Auto View পজ হয়েছে। Deposit করে আবার ON করুন!",
                ),
                keyboard_rows=main_menu_rows(),
            )
        except Exception:
            pass
        return

    res = smm_api_request({"action": "add", "service": srv["sid"], "link": post_link, "quantity": qty})
    if isinstance(res, dict) and "order" in res:
        oid = int(res["order"])
        with get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO orders (user_id, api_order_id, service_id, service_name, bucket, link, quantity, charge_bdt, status, is_auto) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Processing', 1)",
                (owner_uid, oid, srv["sid"], srv["name"], bucket, post_link, qty, charge_bdt),
            )
            c.execute(
                "UPDATE auto_views SET total_posts = total_posts + 1, total_views_sent = total_views_sent + ? WHERE id = ?",
                (qty, av_id),
            )
            conn.commit()

        post_to_order_channel(oid, bucket, srv["name"], qty, charge_bdt, owner_uid, is_auto=True)
        rem_bal = get_user_data(owner_uid)["balance"]
        try:
            bot.send_message(
                owner_uid,
                box(
                    "AUTO VIEW ORDERED",
                    f"Chat: <b>{html.escape(title or str(chat_id))}</b>\n"
                    f"Order ID: <b>#{oid}</b>\n"
                    f"Views: <b>{qty}</b> | Cut: <b>-{charge_bdt:.2f} BDT</b>\n"
                    f"Remaining Balance: <b>{rem_bal:.2f} BDT</b>\n"
                    f"Link: {post_link}",
                ),
            )
        except Exception:
            pass
    else:
        refund_order_deduction(owner_uid, charge_bdt, qty)


# ==========================================
# LIVE STATS, LEADERBOARD & USER LOOKUP CARD
# ==========================================
def build_live_leaderboard_text(viewer_uid):
    now_ts = int(time.time())
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM users")
        total_users = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM users WHERE last_active >= ?", (now_ts - 300,))
        live_5m = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM users WHERE last_active >= ?", (now_ts - 86400,))
        active_24h = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM auto_views WHERE enabled = 1")
        active_av = c.fetchone()[0]
        c.execute("SELECT IFNULL(SUM(quantity), 0), COUNT(*) FROM orders")
        tot_views_all, tot_orders_all = c.fetchone()

        c.execute(
            "SELECT user_id, first_name, username, total_views, total_spent "
            "FROM users WHERE banned = 0 ORDER BY total_views DESC, total_spent DESC LIMIT 10"
        )
        top_rows = c.fetchall()

        c.execute(
            "SELECT COUNT(*) + 1 FROM users WHERE banned = 0 AND total_views > (SELECT IFNULL(total_views, 0) FROM users WHERE user_id = ?)",
            (viewer_uid,),
        )
        my_rank = c.fetchone()[0]

    my_data = get_user_data(viewer_uid)

    lb_lines = []
    medals = {1: "[#1]", 2: "[#2]", 3: "[#3]"}
    for idx, (uid_r, fname, uname, t_views, t_spent) in enumerate(top_rows, start=1):
        tag = medals.get(idx, f"#{idx}")
        disp = f"@{html.escape(uname)}" if uname else html.escape(fname or f"User {str(uid_r)[-4:]}")
        you_mark = " <b>(YOU)</b>" if uid_r == viewer_uid else ""
        lb_lines.append(
            f"{tag} <b>{disp}</b>{you_mark}\n"
            f"     Views: <b>{int(t_views or 0):,}</b> | Spent: <b>{float(t_spent or 0):.2f} BDT</b>"
        )

    lb_text = "\n".join(lb_lines) if lb_lines else "No leaderboard data yet."

    body = (
        f"<b>LIVE BOT PULSE</b>\n"
        f"• Live Online Now (5m): <b>{live_5m}</b>\n"
        f"• Active Today (24h): <b>{active_24h}</b>\n"
        f"• Total Registered Users: <b>{total_users}</b>\n"
        f"• Active Auto-View Chats: <b>{active_av}</b>\n"
        f"• Total Views Delivered: <b>{int(tot_views_all or 0):,}</b> ({tot_orders_all} orders)\n\n"
        f"<b>TOP 10 LIVE LEADERBOARD</b>\n"
        f"{lb_text}\n\n"
        f"<b>Your Live Rank:</b> <b>#{my_rank}</b> | Views: <b>{my_data['total_views']:,}</b> | Spent: <b>{my_data['total_spent']:.2f} BDT</b>"
    )
    return box("LIVE USERS & LEADERBOARD", body)


def build_admin_user_card(query_str):
    q = query_str.strip().lstrip("@")
    with get_conn() as conn:
        c = conn.cursor()
        if q.isdigit():
            c.execute(
                "SELECT user_id, username, first_name, balance, ref_earnings, total_spent, total_views, banned, ban_reason, last_active "
                "FROM users WHERE user_id = ?",
                (int(q),),
            )
        else:
            c.execute(
                "SELECT user_id, username, first_name, balance, ref_earnings, total_spent, total_views, banned, ban_reason, last_active "
                "FROM users WHERE LOWER(username) = LOWER(?)",
                (q,),
            )
        row = c.fetchone()
        if not row:
            return None, None, None
        t_uid = row[0]
        c.execute("SELECT COUNT(*) FROM orders WHERE user_id = ?", (t_uid,))
        o_cnt = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM auto_views WHERE user_id = ?", (t_uid,))
        av_cnt = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM users WHERE referred_by = ?", (t_uid,))
        ref_cnt = c.fetchone()[0]

    _, uname, fname, bal, ref_earn, t_spent, t_views, banned, ban_reason, last_act = row
    role = "SUPER ADMIN" if t_uid == ADMIN_ID else ("BOT ADMIN" if is_bot_staff(t_uid) else "USER")
    status = f"BANNED ({html.escape(ban_reason)})" if banned else "ACTIVE"
    ago = max(0, int(time.time()) - int(last_act or 0))
    ago_txt = "Online now" if ago < 300 else f"{ago // 60}m ago"

    txt = box(
        "USER PROFILE & BALANCE CHECK",
        f"Name: <b>{html.escape(fname or 'User')}</b>\n"
        f"Username: {'@' + html.escape(uname) if uname else 'None'}\n"
        f"Telegram ID: <code>{t_uid}</code>\n"
        f"Role: <b>{role}</b> | Status: <b>{status}</b>\n"
        f"Last Seen: <b>{ago_txt}</b>\n\n"
        f"Balance: <b>{float(bal):.2f} BDT</b>\n"
        f"Total Spent: <b>{float(t_spent):.2f} BDT</b>\n"
        f"Total Views: <b>{int(t_views):,}</b>\n"
        f"Orders: <b>{o_cnt}</b> | Auto-View Chats: <b>{av_cnt}</b>\n"
        f"Referrals: <b>{ref_cnt}</b> (Earned: {float(ref_earn):.2f} BDT)",
    )
    inline = [[
        {
            "text": "Unban User" if banned else "Ban User",
            "callback_data": f"adm_ban_tog_{t_uid}",
            "style": "success" if banned else "danger",
        },
        {"text": "Refresh Info", "callback_data": f"adm_uinfo_{t_uid}", "style": "primary"},
    ]]
    return txt, inline, t_uid


# ==========================================
# CHANNEL POSTS (ORDER + DEPOSIT WITH PHOTO)
# ==========================================
def post_to_order_channel(oid, bucket, sname, qty, charge_bdt, uid, is_auto=False):
    ch_id = str(get_setting("order_channel_id"))
    if ch_id == "0":
        return
    cat_label = bucket.replace("_", " ").upper()
    mode_lbl = "AUTO VIEW ORDER" if is_auto else "NEW ORDER PLACED"
    msg = (
        f"<b>{mode_lbl}</b>\n"
        f"────────────────────────\n"
        f"Order ID: <b>#{oid}</b>\n"
        f"Category: <b>{cat_label}</b>\n"
        f"Service: <b>{html.escape(sname)}</b>\n"
        f"Quantity: <b>{qty}</b>\n"
        f"Charge: <b>{charge_bdt:.2f} BDT</b>\n"
        f"User ID: <code>{uid}</code>\n"
        f"Status: <b>Processing</b>\n"
        f"────────────────────────\n"
        f"<i>{get_setting('panel_name')}</i>"
    )
    try:
        send_channel_post(ch_id, msg)
    except Exception:
        pass


def post_deposit_to_channel(uid, method, amount_bdt, trx_id):
    ch_id = str(get_setting("order_channel_id"))
    if ch_id == "0":
        return
    msg = (
        f"<b>NEW DEPOSIT APPROVED</b>\n"
        f"────────────────────────\n"
        f"Method: <b>{method}</b>\n"
        f"Amount: <b>{amount_bdt:.2f} BDT</b>\n"
        f"TrxID: <code>{trx_id}</code>\n"
        f"User ID: <code>{uid}</code>\n"
        f"Status: <b>Credited</b>\n"
        f"────────────────────────\n"
        f"<i>{get_setting('panel_name')}</i>"
    )
    try:
        send_channel_post(ch_id, msg)
    except Exception:
        pass


# ==========================================
# AUTO DEPOSIT SYSTEM (SMS Forwarder + TON + Referral)
# ==========================================
def parse_bd_payment_sms(text, sender=""):
    combined = f"{sender} {text}"
    low = combined.lower()
    if "bkash" in low or "trxid" in low:
        method = "bKash"
    elif "nagad" in low or "txnid" in low:
        method = "Nagad"
    else:
        return None

    amt_match = re.search(r"(?:tk|bdt)\s*([\d,]+(?:\.\d{1,2})?)", combined, re.IGNORECASE)
    trx_match = re.search(r"(?:trxid|txnid|txid)\s*[:\s]*([A-Z0-9]{6,16})", combined, re.IGNORECASE)
    if not amt_match or not trx_match:
        return None

    return {
        "method": method,
        "amount": float(amt_match.group(1).replace(",", "")),
        "trx_id": trx_match.group(1).upper(),
    }


def credit_referral_bonus(uid, deposit_bdt):
    u = get_user_data(uid)
    ref_id = u["referred_by"]
    ref_pct = float(get_setting("ref_percent") or 0)
    if not ref_id or ref_pct <= 0:
        return
    bonus = round(deposit_bdt * (ref_pct / 100.0), 2)
    if bonus <= 0:
        return
    with balance_lock:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE users SET balance = balance + ?, ref_earnings = ref_earnings + ? WHERE user_id = ?", (bonus, bonus, ref_id))
            conn.commit()
    try:
        send_styled(
            ref_id,
            box(
                "REFERRAL AUTO-CREDIT",
                f"Your referral made a deposit!\n"
                f"Commission Credited: <b>+{bonus:.2f} BDT</b>\n"
                f"Available Balance: <b>{get_user_data(ref_id)['balance']:.2f} BDT</b>",
            ),
            keyboard_rows=main_menu_rows(),
        )
    except Exception:
        pass


def approve_deposit(dep_id, actual_bdt=None):
    with balance_lock:
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT user_id, method, trx_id, amount_bdt, status FROM deposits WHERE id = ?", (dep_id,))
            row = c.fetchone()
            if not row or row[4] == "Approved":
                return False, "Already processed"
            uid, method, trx_id, req_bdt, _ = row
            final_bdt = round(float(actual_bdt if actual_bdt is not None else req_bdt), 2)

            c.execute("UPDATE deposits SET status = 'Approved', amount_bdt = ? WHERE id = ?", (final_bdt, dep_id))
            c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (final_bdt, uid))
            conn.commit()

    credit_referral_bonus(uid, final_bdt)
    post_deposit_to_channel(uid, method, final_bdt, trx_id)
    new_bal = get_user_data(uid)["balance"]

    try:
        send_styled(
            uid,
            box(
                "AUTO DEPOSIT APPROVED",
                f"Status: <b>SUCCESS</b>\n"
                f"Method: <b>{method}</b>\n"
                f"Credited: <b>{final_bdt:.2f} BDT</b>\n"
                f"TrxID: <code>{trx_id}</code>\n"
                f"Available Balance: <b>{new_bal:.2f} BDT</b>",
            ),
            keyboard_rows=main_menu_rows(),
        )
    except Exception:
        pass
    return True, final_bdt


def process_incoming_sms(raw_text, sender=""):
    parsed = parse_bd_payment_sms(raw_text, sender=sender)
    if not parsed:
        return False, None

    with get_conn() as conn:
        c = conn.cursor()
        try:
            c.execute(
                "INSERT INTO incoming_sms (method, trx_id, amount, raw_text) VALUES (?, ?, ?, ?)",
                (parsed["method"], parsed["trx_id"], parsed["amount"], raw_text),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return True, parsed

        c.execute("SELECT id, user_id FROM deposits WHERE trx_id = ? AND status = 'Pending'", (parsed["trx_id"],))
        pending = c.fetchone()
        if pending:
            c.execute("UPDATE incoming_sms SET used = 1, used_by = ? WHERE trx_id = ?", (pending[1], parsed["trx_id"]))
            conn.commit()

    if pending:
        approve_deposit(pending[0], actual_bdt=parsed["amount"])
    else:
        try:
            bot.send_message(
                ADMIN_ID,
                f"<b>[AUTO SMS RECEIVED]</b>\n{parsed['method']} | <b>{parsed['amount']} BDT</b> | TrxID: <code>{parsed['trx_id']}</code>",
            )
        except Exception:
            pass
    return True, parsed


class SmsWebhookHandler(BaseHTTPRequestHandler):
    def _handle(self):
        parsed_url = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed_url.query)
        length = int(self.headers.get("Content-Length", 0))
        raw_bytes = self.rfile.read(length) if length > 0 else b""
        body = raw_bytes.decode("utf-8", errors="ignore")

        data = {}
        if body:
            try:
                data = json.loads(body, strict=False)
            except Exception:
                m_txt = re.search(r'"text"\s*:\s*"(.*?)"\s*,\s*"sentStamp"', body, re.DOTALL)
                m_frm = re.search(r'"from"\s*:\s*"(.*?)"', body, re.DOTALL)
                if m_txt:
                    data["text"] = m_txt.group(1)
                if m_frm:
                    data["from"] = m_frm.group(1)
                if not data:
                    form = urllib.parse.parse_qs(body)
                    data = {k: v[0] for k, v in form.items() if v}

        expected_secret = get_setting("sms_secret")
        url_secret = data.get("secret") or (qs.get("secret") or [""])[0]
        x_sig = self.headers.get("X-Signature", "")

        hmac_ok = False
        if x_sig and expected_secret:
            calc_sig = hmac.new(expected_secret.encode(), raw_bytes, hashlib.sha256).hexdigest()
            hmac_ok = hmac.compare_digest(calc_sig.lower(), x_sig.lower())

        if url_secret != expected_secret and not hmac_ok:
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"invalid secret"}')
            return

        sender = data.get("from") or data.get("sender") or ""
        msg = (
            data.get("message")
            or data.get("msg")
            or data.get("text")
            or (qs.get("message") or qs.get("msg") or qs.get("text") or [""])[0]
        )

        print(f"[SMS WEBHOOK] From: {sender} | Text: {msg}")
        ok, parsed = process_incoming_sms(msg, sender=sender)

        if not ok and msg:
            try:
                bot.send_message(
                    ADMIN_ID,
                    f"<b>[SMS FORWARDER TEST OK]</b>\nFrom: <code>{html.escape(sender)}</code>\nText: <code>{html.escape(msg[:200])}</code>",
                )
            except Exception:
                pass

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True, "parsed": parsed}).encode())

    def do_POST(self):
        self._handle()

    def do_GET(self):
        self._handle()

    def log_message(self, format, *args):
        pass


def start_sms_webhook_server():
    try:
        server = HTTPServer(("0.0.0.0", SMS_WEBHOOK_PORT), SmsWebhookHandler)
        server.serve_forever()
    except Exception as e:
        print(f"[WEBHOOK NOTE] Port {SMS_WEBHOOK_PORT}: {e}")


def verify_ton_blockchain_deposit(user_id):
    wallet = get_setting("ton_wallet")
    memo_tag = f"DEP{user_id}"
    try:
        url = f"https://toncenter.com/api/v2/getTransactions?address={wallet}&limit=20"
        resp = requests.get(url, timeout=15).json()
        if not resp.get("ok"):
            return False, "TON network busy. Try again in 30 seconds."

        ton_bdt_rate = float(get_setting("ton_bdt_rate") or 660)

        for tx in resp.get("result", []):
            in_msg = tx.get("in_msg") or {}
            msg_comment = (in_msg.get("message") or "").strip()
            val_nano = int(in_msg.get("value") or 0)
            tx_hash = (tx.get("transaction_id") or {}).get("hash", "")

            if val_nano <= 0 or not tx_hash:
                continue
            if memo_tag.lower() not in msg_comment.lower():
                continue

            with balance_lock:
                with get_conn() as conn:
                    c = conn.cursor()
                    c.execute("SELECT id FROM deposits WHERE trx_id = ?", (tx_hash,))
                    if c.fetchone():
                        continue

                    ton_amount = val_nano / 1e9
                    bdt = round(ton_amount * ton_bdt_rate, 2)
                    c.execute(
                        "INSERT INTO deposits (user_id, method, trx_id, amount_bdt, status) VALUES (?, 'TON', ?, ?, 'Approved')",
                        (user_id, tx_hash, bdt),
                    )
                    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bdt, user_id))
                    conn.commit()
            credit_referral_bonus(user_id, bdt)
            post_deposit_to_channel(user_id, "TON Coin", bdt, tx_hash)
            return True, f"Verified {ton_amount:.4f} TON ({bdt:.2f} BDT) automatically!"
        return False, f"No new transaction found with Memo: {memo_tag}"
    except Exception as e:
        return False, f"TON Check Error: {e}"


# ==========================================
# BOT HANDLERS (CHANNEL + GROUP + PRIVATE)
# ==========================================
@bot.my_chat_member_handler()
def handle_my_chat_member(update):
    chat = update.chat
    new_status = update.new_chat_member.status
    actor = update.from_user

    if new_status not in ("administrator", "creator"):
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT user_id, chat_title FROM auto_views WHERE chat_id = ? AND enabled = 1", (chat.id,))
            row = c.fetchone()
            if row:
                c.execute("UPDATE auto_views SET enabled = 0 WHERE chat_id = ?", (chat.id,))
                conn.commit()
        if row:
            try:
                send_styled(
                    row[0],
                    box(
                        "BOT REMOVED FROM ADMIN",
                        f"<b>{html.escape(row[1] or str(chat.id))}</b> থেকে বটের Admin ক্ষমতা সরানো হয়েছে।\n"
                        f"সতর্কতা: বটকে Admin না রাখলে Auto View দেওয়া হবে না!",
                    ),
                    keyboard_rows=main_menu_rows(),
                )
            except Exception:
                pass
    else:
        if actor and actor.id != BOT_ID:
            banned, _ = is_user_banned(actor.id)
            if banned:
                return
            ensure_user(actor.id, actor.username, actor.first_name)
            try:
                send_styled(
                    actor.id,
                    box(
                        "BOT ADDED AS ADMIN",
                        f"<b>{html.escape(chat.title or str(chat.id))}</b>-এ বট Admin হয়েছে!\n"
                        f"Chat ID: <code>{chat.id}</code>\n\n"
                        f"নিচের বাটনে ১-ক্লিক করেই সাথে সাথে <b>Auto View</b> চালু করুন এবং কতগুলো ভিউ নিবেন তা সিলেক্ট করুন:",
                    ),
                    inline_rows=[
                        [{"text": "Enable 100 Views/Post", "callback_data": f"av_qadd_{chat.id}_100", "style": "success"},
                         {"text": "Enable 500 Views/Post", "callback_data": f"av_qadd_{chat.id}_500", "style": "success"}],
                        [{"text": "Enable 1000 Views/Post", "callback_data": f"av_qadd_{chat.id}_1000", "style": "primary"},
                         {"text": "Enable 5000 Views/Post", "callback_data": f"av_qadd_{chat.id}_5000", "style": "primary"}],
                    ],
                )
            except Exception:
                pass


@bot.channel_post_handler(content_types=["text", "photo", "video", "document", "audio", "animation", "voice", "sticker"])
def handle_channel_posts(message):
    ch_id = str(get_setting("sms_channel_id"))
    if ch_id != "0" and str(message.chat.id) == ch_id and message.text:
        ok, _ = process_incoming_sms(message.text)
        if not ok:
            try:
                bot.send_message(ADMIN_ID, f"<b>[CHANNEL TEST OK]</b>\nText: <code>{html.escape(message.text[:150])}</code>")
            except Exception:
                pass

    threading.Thread(target=process_auto_view_post, args=(message,), daemon=True).start()


@bot.message_handler(
    chat_types=["group", "supergroup"],
    content_types=["text", "photo", "video", "document", "audio", "animation", "voice", "sticker"],
)
def handle_group_posts(message):
    if message.from_user and message.from_user.is_bot:
        return
    threading.Thread(target=process_auto_view_post, args=(message,), daemon=True).start()


@bot.message_handler(commands=["start", "menu"], chat_types=["private"])
def cmd_start(message):
    uid = message.from_user.id
    ref_by = 0
    parts = (message.text or "").split()
    if len(parts) > 1 and parts[1].startswith("ref_"):
        try:
            ref_by = int(parts[1].replace("ref_", ""))
        except ValueError:
            ref_by = 0

    ensure_user(uid, message.from_user.username, message.from_user.first_name, ref_by=ref_by)
    banned, reason = is_user_banned(uid)
    if banned:
        bot.send_message(message.chat.id, box("ACCOUNT BANNED", f"আপনার অ্যাকাউন্ট ব্যান করা হয়েছে।\nReason: <b>{html.escape(reason)}</b>\nSupport: {get_setting('support_user')}"))
        return

    if get_setting("maintenance_mode") == "1" and not is_bot_staff(uid):
        bot.send_message(message.chat.id, box("MAINTENANCE MODE", "বট বর্তমানে মেইনটেন্যান্স আপডেটে আছে। কিছুক্ষণ পর আবার চেষ্টা করুন।"))
        return

    fj_ok, fj_ch, fj_link = check_force_join(uid)
    if not fj_ok:
        send_force_join_prompt(message.chat.id, fj_ch, fj_link)
        return

    user_states.pop(uid, None)
    u = get_user_data(uid)
    rate_1k = float(get_setting("fixed_rate_1k_bdt") or 10)
    send_styled(
        message.chat.id,
        box(
            f"WELCOME TO {get_setting('panel_name')}",
            f"প্রতি 1K মাত্র <b>{rate_1k:.0f} টাকা (BDT)</b>\n"
            f"যে কেউ চ্যানেল/গ্রুপে বটকে Admin দিয়ে Auto View নিতে পারবেন!\n"
            f"শুধুমাত্র Telegram TON সার্ভিস\n\n"
            f"Telegram ID: <code>{uid}</code>\n"
            f"Available Balance: <b>{u['balance']:.2f} BDT</b>\n\n"
            f"নিচের মেনু থেকে প্রয়োজনীয় বাটনে ক্লিক করুন।",
        ),
        keyboard_rows=main_menu_rows(),
    )


@bot.message_handler(commands=["admin"], chat_types=["private"])
def cmd_admin(message):
    uid = message.from_user.id
    if not is_bot_staff(uid):
        return
    touch_user_active(uid)
    user_states.pop(uid, None)
    role_lbl = "SUPER ADMIN" if uid == ADMIN_ID else "BOT SUB-ADMIN"
    send_styled(
        message.chat.id,
        box(f"ADMIN CONTROL PANEL ({role_lbl})", "Select an option from the Admin Menu Bar:"),
        keyboard_rows=admin_menu_rows(),
    )


@bot.callback_query_handler(func=lambda c: True)
def handle_callbacks(call):
    uid = call.from_user.id
    touch_user_active(uid)
    data = call.data or ""

    banned, reason = is_user_banned(uid)
    if banned:
        bot.answer_callback_query(call.id, f"Account Banned: {reason}", show_alert=True)
        return

    if data == "verify_fjoin":
        fj_ok, fj_ch, fj_link = check_force_join(uid)
        if not fj_ok:
            bot.answer_callback_query(call.id, f"আগে {fj_ch}-এ জয়েন করুন!", show_alert=True)
            return
        bot.answer_callback_query(call.id, "Verified! Welcome!")
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        send_styled(call.message.chat.id, box("VERIFIED", "ধন্যবাদ! এখন আপনি বট ব্যবহার করতে পারবেন:"), keyboard_rows=main_menu_rows())
        return

    if data == "open_ticket":
        bot.answer_callback_query(call.id)
        user_states[uid] = {"step": "user_ticket"}
        send_styled(
            call.message.chat.id,
            box("LIVE SUPPORT TICKET", "আপনার সমস্যা বা প্রশ্নটি বিস্তারিত লিখে পাঠান (সরাসরি Admin-এর কাছে যাবে):"),
            keyboard_rows=cancel_rows(),
        )
        return

    if data.startswith("adm_reply_") and is_bot_staff(uid):
        t_uid = int(data.replace("adm_reply_", ""))
        bot.answer_callback_query(call.id)
        user_states[uid] = {"step": "adm_reply_ticket", "target_uid": t_uid}
        send_styled(
            call.message.chat.id,
            box("REPLY TO USER", f"User <code>{t_uid}</code>-এর জন্য আপনার উত্তর লিখুন:"),
            keyboard_rows=cancel_rows(),
        )
        return

    # Button Emoji Picker Callbacks (Admin + Owner)
    if data.startswith("be_pick_") and is_bot_staff(uid):
        idx = int(data.replace("be_pick_", ""))
        if 0 <= idx < len(ALL_CUSTOMIZABLE_BUTTONS):
            bname = ALL_CUSTOMIZABLE_BUTTONS[idx]
            bot.answer_callback_query(call.id)
            user_states[uid] = {"step": "adm_set_btn_emoji", "btn_key": bname}
            cur = get_button_emoji(bname)
            cur_txt = f"ID: <code>{cur[0] or 'None'}</code> | Emoji: {cur[1] or 'None'}" if cur else "Not Set"
            send_styled(
                call.message.chat.id,
                box(
                    "SET BUTTON PREMIUM EMOJI",
                    f"Selected Button: <b>{html.escape(bname)}</b>\n"
                    f"Current: {cur_txt}\n\n"
                    f"এখন এই বাটনের জন্য যেকোনো একটি <b>Telegram Premium Emoji</b> (বা সাধারণ Emoji) এখানে পাঠান!\n"
                    f"(অথবা কাস্টম Emoji ID দিন, মুছতে <code>clear</code> লিখুন)",
                ),
                keyboard_rows=cancel_rows(),
            )
        return

    if data == "be_clear_all" and is_bot_staff(uid):
        clear_all_button_emojis()
        bot.answer_callback_query(call.id, "All button emojis cleared!")
        edit_styled(
            call.message.chat.id,
            call.message.message_id,
            box("BUTTON EMOJI STUDIO", "সব বাটনের ইমোজি মুছে ফেলা হয়েছে!\nনিচের যেকোনো বাটনে ক্লিক করে Premium Emoji সেট করুন:"),
            inline_rows=build_button_emoji_picker_inline(),
        )
        return

    if data == "lb_refresh":
        bot.answer_callback_query(call.id, "Live Board Updated!")
        txt = build_live_leaderboard_text(uid)
        edit_styled(
            call.message.chat.id,
            call.message.message_id,
            txt,
            inline_rows=[[{"text": "Refresh Live Board", "callback_data": "lb_refresh", "style": "success"}]],
        )
        return

    if data.startswith("av_qadd_"):
        try:
            _, _, cid_s, qty_s = data.split("_", 3)
            cid = int(cid_s)
            qty = int(qty_s)
        except Exception:
            bot.answer_callback_query(call.id, "Invalid data")
            return

        if not is_bot_admin(cid):
            bot.answer_callback_query(call.id, "Bot এই চ্যানেল/গ্রুপে Admin নয়!", show_alert=True)
            return

        u_adm = is_user_chat_admin(cid, uid)
        if u_adm is False:
            bot.answer_callback_query(call.id, "আপনি এই চ্যানেল/গ্রুপের Admin নন!", show_alert=True)
            return

        try:
            chat = bot.get_chat(cid)
        except Exception:
            bot.answer_callback_query(call.id, "Chat পাওয়া যায়নি!", show_alert=True)
            return

        if not getattr(chat, "username", None) and not str(chat.id).startswith("-100"):
            bot.answer_callback_query(call.id, "Supergroup বা Public Group/Channel হতে হবে!", show_alert=True)
            return

        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT id, user_id FROM auto_views WHERE chat_id = ?", (cid,))
            existing = c.fetchone()
            if existing and existing[1] != uid and not is_bot_staff(uid):
                bot.answer_callback_query(call.id, "এটি ইতিমধ্যে অন্য অ্যাকাউন্টে যুক্ত আছে!", show_alert=True)
                return
            if existing:
                c.execute(
                    "UPDATE auto_views SET chat_title = ?, chat_username = ?, chat_type = ?, views_per_post = ?, enabled = 1 WHERE id = ?",
                    (chat.title or str(cid), chat.username or "", chat.type, qty, existing[0]),
                )
            else:
                c.execute(
                    "INSERT INTO auto_views (user_id, chat_id, chat_title, chat_username, chat_type, bucket, views_per_post, enabled) "
                    "VALUES (?, ?, ?, ?, ?, 'ton_earning', ?, 1)",
                    (uid, cid, chat.title or str(cid), chat.username or "", chat.type, qty),
                )
            conn.commit()

        rate_1k = float(get_setting("fixed_rate_1k_bdt") or 10)
        cost_post = (rate_1k / 1000.0) * qty
        bot.answer_callback_query(call.id, f"Auto View ON ({qty} Views/Post)!")
        edit_styled(
            call.message.chat.id,
            call.message.message_id,
            box(
                "AUTO VIEW ENABLED",
                f"Chat: <b>{html.escape(chat.title or str(cid))}</b>\n"
                f"Views Per Post: <b>{qty} Views</b> ({cost_post:.2f} BDT/Post)\n"
                f"Status: <b>ON (Admin Verified)</b>\n\n"
                f"এখন থেকে নতুন পোস্ট দিলেই অটো ব্যালেন্স কেটে ভিউ অর্ডার হবে!",
            ),
            inline_rows=[
                [{"text": "100 Views", "callback_data": f"av_qadd_{cid}_100", "style": "success"},
                 {"text": "500 Views", "callback_data": f"av_qadd_{cid}_500", "style": "success"}],
                [{"text": "1000 Views", "callback_data": f"av_qadd_{cid}_1000", "style": "primary"},
                 {"text": "5000 Views", "callback_data": f"av_qadd_{cid}_5000", "style": "primary"}],
            ],
        )
        return

    if data.startswith("adm_uinfo_") and is_bot_staff(uid):
        t_uid = int(data.replace("adm_uinfo_", ""))
        txt, inline, _ = build_admin_user_card(str(t_uid))
        if txt:
            bot.answer_callback_query(call.id, "Refreshed!")
            edit_styled(call.message.chat.id, call.message.message_id, txt, inline_rows=inline)
        else:
            bot.answer_callback_query(call.id, "User not found")
        return

    if data.startswith("adm_ban_tog_") and is_bot_staff(uid):
        t_uid = int(data.replace("adm_ban_tog_", ""))
        if t_uid == ADMIN_ID:
            bot.answer_callback_query(call.id, "Cannot ban Super Admin!", show_alert=True)
            return
        banned_now, _ = is_user_banned(t_uid)
        new_ban = 0 if banned_now else 1
        with get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "UPDATE users SET banned = ?, ban_reason = ? WHERE user_id = ?",
                (new_ban, "" if new_ban == 0 else "Banned by Admin", t_uid),
            )
            if new_ban == 1:
                c.execute("UPDATE auto_views SET enabled = 0 WHERE user_id = ?", (t_uid,))
            conn.commit()
        bot.answer_callback_query(call.id, "User Unbanned!" if new_ban == 0 else "User Banned!")
        txt, inline, _ = build_admin_user_card(str(t_uid))
        if txt:
            edit_styled(call.message.chat.id, call.message.message_id, txt, inline_rows=inline)
        try:
            bot.send_message(t_uid, box("ACCOUNT UNBANNED", "আপনার অ্যাকাউন্ট আনব্যান করা হয়েছে!") if new_ban == 0 else box("ACCOUNT BANNED", "অ্যাডমিন আপনার অ্যাকাউন্ট ব্যান করেছে।"))
        except Exception:
            pass
        return

    if data.startswith(("dep_ok_", "dep_no_")) and is_bot_staff(uid):
        bot.answer_callback_query(call.id)
        act, dep_id_s = data.rsplit("_", 1)
        dep_id = int(dep_id_s)
        if act == "dep_ok":
            ok, res = approve_deposit(dep_id)
            bot.edit_message_text(
                f"[APPROVED] Deposit #{dep_id} ({res} BDT)" if ok else f"[INFO] {res}",
                call.message.chat.id,
                call.message.message_id,
            )
        else:
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("UPDATE deposits SET status = 'Rejected' WHERE id = ? AND status = 'Pending'", (dep_id,))
                conn.commit()
            bot.edit_message_text(f"[REJECTED] Deposit #{dep_id}", call.message.chat.id, call.message.message_id)
        return

    bot.answer_callback_query(call.id)


@bot.message_handler(content_types=["photo"], chat_types=["private"])
def handle_photo_upload(message):
    uid = message.from_user.id
    touch_user_active(uid)
    if not is_bot_staff(uid):
        return
    st = user_states.get(uid)
    if st and st.get("step") == "adm_channel_photo":
        file_id = message.photo[-1].file_id
        set_setting("channel_photo_id", file_id)
        user_states.pop(uid, None)
        send_styled(
            message.chat.id,
            box(
                "CHANNEL PHOTO SAVED",
                "ফটো সেভ হয়েছে!\nএখন থেকে সব <b>Order</b> ও <b>Deposit</b> চ্যানেলে এই ফটোসহ পোস্ট হবে।",
            ),
            keyboard_rows=admin_menu_rows(),
        )


def show_clickable_services(chat_id, uid, bucket, title):
    with get_conn() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT service_id, name, rate_bdt, min_qty, max_qty FROM services WHERE bucket = ? ORDER BY api_rate ASC LIMIT 5",
            (bucket,),
        )
        rows = c.fetchall()
        if not rows:
            c.execute("SELECT service_id, name, rate_bdt, min_qty, max_qty FROM services ORDER BY api_rate ASC LIMIT 1")
            rows = c.fetchall()

    if not rows:
        send_styled(
            chat_id,
            box(title, "এখনো কোনো Telegram TON সার্ভিস সিঙ্ক হয়নি।\nAdmin /admin থেকে Sync Services রান করুন।"),
            keyboard_rows=main_menu_rows(),
        )
        return

    service_map = {}
    kb_rows = []
    info_lines = []

    for sid, name, rate_bdt, mn, mx in rows:
        short_name = name[:24].strip()
        label = f"{short_name} · {rate_bdt:.0f} TK/1K"
        if label in service_map:
            label = f"{short_name[:18]} ({sid}) · {rate_bdt:.0f} TK/1K"
        service_map[label] = {
            "sid": sid,
            "name": name,
            "bucket": bucket,
            "rate_bdt": float(rate_bdt),
            "min": int(mn),
            "max": int(mx),
        }
        kb_rows.append([btn(label)])
        info_lines.append(f"· <b>{html.escape(name)}</b>\n  Price: <b>{rate_bdt:.2f} BDT / 1K</b> (Min {mn} - Max {mx})")

    kb_rows.append([btn("Main Menu")])
    user_states[uid] = {"step": "pick_service", "service_map": service_map}

    send_styled(
        chat_id,
        box(title, "\n\n".join(info_lines) + "\n\n<b>অর্ডার করতে নিচের মেনু বার থেকে সার্ভিস বাটনে ক্লিক করুন:</b>"),
        keyboard_rows=kb_rows,
    )


def resolve_chat_from_input(message, text):
    fwd_chat = getattr(message, "forward_from_chat", None)
    if not fwd_chat:
        origin = getattr(message, "forward_origin", None)
        if origin and hasattr(origin, "chat"):
            fwd_chat = origin.chat
    if fwd_chat:
        return fwd_chat, None

    target = text.strip()
    m_link = re.match(r"https?://t\.me/([A-Za-z0-9_]{4,})", target)
    if m_link and m_link.group(1).lower() not in ("c", "joinchat"):
        target = "@" + m_link.group(1)
    elif target.startswith("t.me/"):
        part = target.split("/", 1)[1].split("/")[0]
        if part and not part.startswith("+") and part != "c":
            target = "@" + part

    try:
        if target.startswith("@") or re.match(r"^-?\d+$", target):
            chat = bot.get_chat(int(target) if re.match(r"^-?\d+$", target) else target)
            return chat, None
    except Exception as e:
        return None, f"Chat পাওয়া যায়নি ({e})। আগে বটকে ওই Channel/Group-এ Admin করুন!"

    return None, "Channel-এর যেকোনো পোস্ট এখানে <b>Forward</b> করুন অথবা <code>@username</code> / Chat ID <code>-100...</code> দিন।"


@bot.message_handler(func=lambda m: True, chat_types=["private"])
def handle_all_text(message):
    uid = message.from_user.id
    raw_text = (message.text or "").strip()
    text = resolve_btn_key(raw_text)
    ensure_user(uid, message.from_user.username, message.from_user.first_name)

    banned, reason = is_user_banned(uid)
    if banned:
        bot.send_message(message.chat.id, box("ACCOUNT BANNED", f"আপনার অ্যাকাউন্ট ব্যান করা হয়েছে।\nReason: <b>{html.escape(reason)}</b>\nSupport: {get_setting('support_user')}"))
        return

    if get_setting("maintenance_mode") == "1" and not is_bot_staff(uid):
        bot.send_message(message.chat.id, box("MAINTENANCE MODE", "বট বর্তমানে মেইনটেন্যান্স আপডেটে আছে। কিছুক্ষণ পর আবার চেষ্টা করুন।"))
        return

    fj_ok, fj_ch, fj_link = check_force_join(uid)
    if not fj_ok:
        send_force_join_prompt(message.chat.id, fj_ch, fj_link)
        return

    if is_bot_staff(uid):
        fwd_chat = getattr(message, "forward_from_chat", None)
        if not fwd_chat:
            origin = getattr(message, "forward_origin", None)
            if origin and hasattr(origin, "chat"):
                fwd_chat = origin.chat

        st_now = user_states.get(uid)
        if fwd_chat and getattr(fwd_chat, "type", "") == "channel":
            if st_now and st_now.get("step") == "adm_order_channel":
                set_setting("order_channel_id", str(fwd_chat.id))
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("ORDER & DEPOSIT CHANNEL SAVED", f"Channel Connected!\nChannel ID: <code>{fwd_chat.id}</code>"),
                    keyboard_rows=admin_menu_rows(),
                )
                return
            elif st_now and st_now.get("step") == "adm_force_join":
                set_setting("force_join_channel", str(fwd_chat.id))
                link = f"https://t.me/{fwd_chat.username}" if getattr(fwd_chat, "username", None) else ""
                set_setting("force_join_link", link)
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("FORCE JOIN SAVED", f"Channel: <code>{fwd_chat.id}</code>\nLink: {link or 'Private (Set invite if needed)'}"),
                    keyboard_rows=admin_menu_rows(),
                )
                return
            elif not st_now:
                set_setting("sms_channel_id", str(fwd_chat.id))
                bot.reply_to(
                    message,
                    f"<b>[SMS CHANNEL CONNECTED]</b>\nChannel ID: <code>{fwd_chat.id}</code>\n\nSms Forwarder-এ এই Chat ID বসান!",
                )
                return

        if not st_now:
            ok_sms, parsed = process_incoming_sms(raw_text)
            if ok_sms and parsed:
                bot.reply_to(
                    message,
                    f"<b>[AUTO-DEPOSIT SMS RECORDED]</b>\n"
                    f"{parsed['method']} | {parsed['amount']} BDT | TrxID: <code>{parsed['trx_id']}</code>",
                )
                return

    if text in ALL_NAV_KEYS:
        user_states.pop(uid, None)

    if text == "Main Menu":
        send_styled(message.chat.id, box("MAIN MENU", "নিচের মেনু থেকে অপশন নির্বাচন করুন:"), keyboard_rows=main_menu_rows())
        return

    if text == "TON EARNING":
        show_clickable_services(message.chat.id, uid, "ton_earning", "TELEGRAM TON EARNING (10 BDT/1K)")
        return

    if text == "CPM TON":
        show_clickable_services(message.chat.id, uid, "cpm_ton", "TELEGRAM CPM TON (10 BDT/1K)")
        return

    if text == "HIGH CPM":
        show_clickable_services(message.chat.id, uid, "high_cpm", "TELEGRAM HIGH CPM (10 BDT/1K)")
        return

    # ---------- DAILY BONUS ----------
    if text == "DAILY BONUS":
        bonus_bdt = float(get_setting("daily_bonus_bdt") or 0)
        if bonus_bdt <= 0:
            send_styled(message.chat.id, box("DAILY BONUS", "Daily Bonus বর্তমানে বন্ধ আছে।"), keyboard_rows=main_menu_rows())
            return

        now_ts = int(time.time())
        with balance_lock:
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT last_daily_claim FROM users WHERE user_id = ?", (uid,))
                row = c.fetchone()
                last_claim = int(row[0] or 0) if row else 0
                if now_ts - last_claim < 86400:
                    rem = 86400 - (now_ts - last_claim)
                    hrs = rem // 3600
                    mins = (rem % 3600) // 60
                    send_styled(
                        message.chat.id,
                        box("DAILY BONUS", f"আপনি আজকের বোনাস নিয়ে নিয়েছেন!\nআবার নিতে পারবেন: <b>{hrs}h {mins}m</b> পর।"),
                        keyboard_rows=main_menu_rows(),
                    )
                    return
                c.execute("UPDATE users SET balance = balance + ?, last_daily_claim = ? WHERE user_id = ?", (bonus_bdt, now_ts, uid))
                conn.commit()
        new_bal = get_user_data(uid)["balance"]
        send_styled(
            message.chat.id,
            box("DAILY BONUS CLAIMED", f"আপনি পেয়েছেন: <b>+{bonus_bdt:.2f} BDT</b>\nAvailable Balance: <b>{new_bal:.2f} BDT</b>"),
            keyboard_rows=main_menu_rows(),
        )
        return

    # ---------- AUTO VIEW MENU ----------
    if text == "AUTO VIEW":
        show_auto_view_dashboard(message.chat.id, uid)
        return

    if text == "Pause All AutoView":
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE auto_views SET enabled = 0 WHERE user_id = ?", (uid,))
            cnt = c.rowcount
            conn.commit()
        send_styled(
            message.chat.id,
            box("ALL AUTO VIEWS PAUSED", f"আপনার <b>{cnt}</b> টি Channel/Group-এর Auto View সাময়িকভাবে OFF করা হয়েছে।"),
            keyboard_rows=auto_view_menu_rows(),
        )
        return

    if text == "Add Channel / Group":
        user_states[uid] = {"step": "av_add_chat"}
        send_styled(
            message.chat.id,
            box(
                "ADD AUTO VIEW CHANNEL / GROUP",
                "1. আগে আমাদের বটকে আপনার Channel বা Supergroup-এ <b>Admin</b> বানান।\n"
                "2. তারপর ওই Channel-এর একটি পোস্ট এখানে <b>Forward</b> করুন\n"
                "   অথবা আপনার Channel/Group-এর <code>@username</code> বা ID (<code>-100...</code>) পাঠান:\n\n"
                "<i>(বট Admin না থাকলে Auto View যুক্ত হবে না ও ভিউ দিবে না)</i>",
            ),
            keyboard_rows=cancel_rows(),
        )
        return

    if text in ("Set Views Per Post", "Select View Service", "Toggle ON / OFF", "Remove Channel"):
        rows = get_user_auto_views(uid)
        if not rows:
            send_styled(
                message.chat.id,
                box("AUTO VIEW", "প্রথমে <b>Add Channel / Group</b> দিয়ে একটি Channel/Group যুক্ত করুন।"),
                keyboard_rows=auto_view_menu_rows(),
            )
            return

        action_map = {
            "Set Views Per Post": "av_pick_qty",
            "Select View Service": "av_pick_bucket",
            "Toggle ON / OFF": "av_toggle_exec",
            "Remove Channel": "av_remove_exec",
        }
        next_step = action_map[text]

        if len(rows) == 1:
            av_id, cid, title, uname, ctype, bucket, views_qty, enabled, _, _ = rows[0]
            if next_step == "av_toggle_exec":
                if not enabled and not is_bot_admin(cid):
                    send_styled(
                        message.chat.id,
                        box("ADMIN REQUIRED", f"<b>{html.escape(title)}</b>-এ বট Admin নয়! আগে বটকে Admin করুন।"),
                        keyboard_rows=auto_view_menu_rows(),
                    )
                    return
                new_en = 0 if enabled else 1
                with get_conn() as conn:
                    c = conn.cursor()
                    c.execute("UPDATE auto_views SET enabled = ? WHERE id = ?", (new_en, av_id))
                    conn.commit()
                send_styled(
                    message.chat.id,
                    box("AUTO VIEW STATUS", f"<b>{html.escape(title)}</b> এখন <b>{'ON' if new_en else 'OFF'}</b> করা হয়েছে!"),
                    keyboard_rows=auto_view_menu_rows(),
                )
                return

            if next_step == "av_remove_exec":
                with get_conn() as conn:
                    c = conn.cursor()
                    c.execute("DELETE FROM auto_views WHERE id = ?", (av_id,))
                    conn.commit()
                send_styled(
                    message.chat.id,
                    box("REMOVED", f"<b>{html.escape(title)}</b> Auto View তালিকা থেকে মুছে ফেলা হয়েছে।"),
                    keyboard_rows=auto_view_menu_rows(),
                )
                return

            if next_step == "av_pick_qty":
                user_states[uid] = {"step": "av_set_qty", "av_id": av_id, "title": title}
                send_styled(
                    message.chat.id,
                    box(
                        "CLICK VIEWS PER POST",
                        f"Chat: <b>{html.escape(title)}</b>\n"
                        f"Current Views/Post: <b>{views_qty}</b>\n\n"
                        f"নিচের বাটনে ক্লিক করে সিলেক্ট করুন প্রতি পোস্টে কতগুলো ভিউ নিবেন:",
                    ),
                    keyboard_rows=auto_view_qty_rows(),
                )
                return

            if next_step == "av_pick_bucket":
                user_states[uid] = {"step": "av_set_bucket", "av_id": av_id, "title": title}
                send_styled(
                    message.chat.id,
                    box("SELECT VIEW SERVICE", f"Chat: <b>{html.escape(title)}</b>\nনিচের বাটন থেকে সার্ভিস সিলেক্ট করুন:"),
                    keyboard_rows=auto_view_bucket_rows(),
                )
                return

        chat_map = {}
        kb_rows = []
        for aid, cid, title, uname, ctype, bucket, views_qty, enabled, _, _ in rows:
            lbl = f"{(title or str(cid))[:22]} ({'ON' if enabled else 'OFF'} · {views_qty})"
            if lbl in chat_map:
                lbl = f"{(title or '')[:15]} [{aid}]"
            chat_map[lbl] = {"av_id": aid, "cid": cid, "title": title or str(cid), "enabled": enabled, "views": views_qty}
            kb_rows.append([btn(lbl)])
        kb_rows.append([btn("AUTO VIEW")])

        user_states[uid] = {"step": "av_select_chat", "target_action": next_step, "chat_map": chat_map}
        send_styled(
            message.chat.id,
            box("SELECT CHANNEL / GROUP", "নিচের বাটন থেকে Channel/Group সিলেক্ট করুন:"),
            keyboard_rows=kb_rows,
        )
        return

    # ---------- LIVE LEADERBOARD ----------
    if text == "LIVE LEADERBOARD":
        txt = build_live_leaderboard_text(uid)
        send_styled(
            message.chat.id,
            txt,
            inline_rows=[[{"text": "Refresh Live Board", "callback_data": "lb_refresh", "style": "success"}]],
        )
        return

    # ---------- MY ORDERS ----------
    if text == "MY ORDERS":
        with get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "SELECT api_order_id, service_name, quantity, charge_bdt, status, is_auto FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 8",
                (uid,),
            )
            rows = c.fetchall()
        if not rows:
            send_styled(message.chat.id, box("MY ORDERS", "আপনার কোনো অর্ডার নেই।"), keyboard_rows=main_menu_rows())
            return

        lines = []
        for oid, sname, qty, chg, st, is_auto in rows:
            if "Refunded" not in str(st) and st != "Completed":
                resp = smm_api_request({"action": "status", "order": oid})
                live = resp.get("status", st) if isinstance(resp, dict) else st
            else:
                live = st
            tag = "[AUTO]" if is_auto else "[MANUAL]"
            lines.append(f"#{oid} {tag} · {qty} views · {chg:.2f} BDT · <b>{live}</b>")
        send_styled(message.chat.id, box("MY LIVE ORDERS", "\n".join(lines)), keyboard_rows=main_menu_rows())
        return

    # ---------- PROMO CODE ----------
    if text == "PROMO CODE":
        user_states[uid] = {"step": "redeem_promo"}
        send_styled(
            message.chat.id,
            box("REDEEM PROMO CODE", "আপনার Promo / Gift Code লিখুন (যেমন: <code>TON50</code>):"),
            keyboard_rows=cancel_rows(),
        )
        return

    if text == "DEPOSIT":
        u = get_user_data(uid)
        send_styled(
            message.chat.id,
            box(
                "AUTO DEPOSIT CENTER",
                f"Available Balance: <b>{u['balance']:.2f} BDT</b>\n"
                f"Minimum Deposit: <b>{get_setting('min_deposit_bdt')} BDT</b>\n\n"
                f"নিচের মেনু থেকে ডিপোজিট মাধ্যম সিলেক্ট করুন:",
            ),
            keyboard_rows=deposit_menu_rows(),
        )
        return

    if text == "Transfer Balance":
        u = get_user_data(uid)
        user_states[uid] = {"step": "transfer_bal"}
        send_styled(
            message.chat.id,
            box(
                "BALANCE TRANSFER",
                f"Your Balance: <b>{u['balance']:.2f} BDT</b>\n\n"
                f"যে ইউজারকে ব্যালেন্স পাঠাবেন তার ID ও টাকার পরিমাণ লিখুন:\n"
                f"Format: <code>USER_ID AMOUNT</code>\n"
                f"Example: <code>123456789 50</code>",
            ),
            keyboard_rows=cancel_rows(),
        )
        return

    if text == "SUPPORT":
        u = get_user_data(uid)
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT api_order_id, bucket, status FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 5", (uid,))
            rows = c.fetchall()

        if rows:
            ol = []
            for oid, bucket, st in rows:
                resp = smm_api_request({"action": "status", "order": oid})
                live = resp.get("status", st) if isinstance(resp, dict) else st
                cat = (bucket or "ORDER").replace("_", " ").upper()
                ol.append(f"#{oid} · {cat} · <b>{live}</b>")
            order_txt = "\n".join(ol)
        else:
            order_txt = "No recent orders."

        ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{uid}" if BOT_USERNAME else f"ref_{uid}"
        send_styled(
            message.chat.id,
            box(
                "Account Overview",
                f"Telegram ID: <code>{uid}</code>\n"
                f"Available Balance: <b>{u['balance']:.2f} BDT</b>\n"
                f"Total Views Ordered: <b>{u['total_views']:,}</b>\n"
                f"Total Spent: <b>{u['total_spent']:.2f} BDT</b>\n"
                f"Total Referral Rewards: <b>{u['ref_earnings']:.2f} BDT</b>\n"
                f"Referral Auto-Credit: <b>ON ({get_setting('ref_percent')}%)</b>\n"
                f"Referral Link: <code>{ref_link}</code>\n"
                f"Support: {get_setting('support_user')}\n\n"
                f"<b>Recent Orders</b>\n{order_txt}",
            ),
            inline_rows=[[{"text": "Send Message to Admin", "callback_data": "open_ticket", "style": "primary"}]],
        )
        return

    if text in ("bKash Auto", "Nagad Auto"):
        method = "bKash" if "bKash" in text else "Nagad"
        num = get_setting("bkash_number") if method == "bKash" else get_setting("nagad_number")
        user_states[uid] = {"step": "dep_amount", "method": method}
        send_styled(
            message.chat.id,
            box(
                f"{method.upper()} AUTO DEPOSIT",
                f"1. Send Money to this {method} number:\n"
                f"<code>{num}</code>\n\n"
                f"2. Minimum Deposit: <b>{get_setting('min_deposit_bdt')} BDT</b>\n\n"
                f"কত টাকা (BDT) পাঠিয়েছেন তা লিখুন (যেমন: <code>500</code>):",
            ),
            keyboard_rows=cancel_rows(),
        )
        return

    if text == "TON Coin Auto":
        wallet = get_setting("ton_wallet")
        memo = f"DEP{uid}"
        send_styled(
            message.chat.id,
            box(
                "TON COIN AUTO DEPOSIT",
                f"1. Send TON to Wallet:\n<code>{wallet}</code>\n\n"
                f"2. MUST put Memo / Comment:\n<code>{memo}</code>\n\n"
                f"3. Rate: <b>1 TON = {get_setting('ton_bdt_rate')} BDT</b>\n"
                f"4. পাঠানোর পর <b>Check TON Payment Now</b> বাটনে চাপ দিন:",
            ),
            keyboard_rows=ton_verify_rows(),
        )
        return

    if text == "Check TON Payment Now":
        show_loading_bar(message.chat.id, "VERIFYING TON BLOCKCHAIN")
        ok, msg = verify_ton_blockchain_deposit(uid)
        send_styled(
            message.chat.id,
            box("TON VERIFICATION", msg),
            keyboard_rows=main_menu_rows() if ok else ton_verify_rows(),
        )
        return

    if text == "Deposit History":
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT method, trx_id, amount_bdt, status FROM deposits WHERE user_id = ? ORDER BY id DESC LIMIT 10", (uid,))
            rows = c.fetchall()
        if not rows:
            send_styled(message.chat.id, box("DEPOSIT HISTORY", "No deposits found."), keyboard_rows=deposit_menu_rows())
            return
        lines = [f"· {m} | {bdt:.2f} BDT | <code>{trx}</code> | <b>{st}</b>" for m, trx, bdt, st in rows]
        send_styled(message.chat.id, box("DEPOSIT HISTORY", "\n".join(lines)), keyboard_rows=deposit_menu_rows())
        return

    # ---------- ADMIN PANEL (OWNER + SUB-ADMINS) ----------
    if is_bot_staff(uid):
        if text == "Admin Panel":
            send_styled(message.chat.id, box("ADMIN CONTROL PANEL", "Select an option:"), keyboard_rows=admin_menu_rows())
            return

        if text == "Button Emojis":
            send_styled(
                message.chat.id,
                box(
                    "BUTTON PREMIUM EMOJI STUDIO",
                    "নিচের যেকোনো বাটনে ক্লিক করে আপনার পছন্দের <b>Telegram Premium Emoji</b> সেট করুন!\n"
                    "<i>(Normal Bot ও Premium Bot উভয়েই অটোমেটিক কাজ করবে!)</i>",
                ),
                inline_rows=build_button_emoji_picker_inline(),
            )
            return

        if text == "Header Emoji":
            user_states[uid] = {"step": "adm_header_emoji"}
            cur_h = format_header_emoji() or "Not Set"
            send_styled(
                message.chat.id,
                box(
                    "HEADER PREMIUM EMOJI",
                    f"Current Header Emoji: {cur_h}\n\n"
                    f"এখন বটের সব মেসেজের টাইটেলে দেখানোর জন্য যেকোনো একটি <b>Premium Emoji</b> (বা সাধারণ Emoji) পাঠান!\n"
                    f"(মুছে ফেলতে <code>clear</code> লিখুন)",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Maintenance Mode":
            cur = get_setting("maintenance_mode")
            nxt = "0" if cur == "1" else "1"
            set_setting("maintenance_mode", nxt)
            send_styled(
                message.chat.id,
                box("MAINTENANCE MODE", f"Maintenance Mode এখন <b>{'ON (Bot Locked for Users)' if nxt == '1' else 'OFF (Bot Live)'}</b> করা হয়েছে!"),
                keyboard_rows=admin_menu_rows(),
            )
            return

        if text == "Force Join Setup":
            user_states[uid] = {"step": "adm_force_join"}
            cur_fj = get_setting("force_join_channel") or "OFF"
            send_styled(
                message.chat.id,
                box(
                    "FORCE JOIN CHANNEL SETUP",
                    f"Current Channel: <code>{cur_fj}</code>\n\n"
                    f"বটকে চ্যানেলে Admin করে ওই চ্যানেলের <code>@username</code> বা চ্যানেল থেকে একটি মেসেজ <b>Forward</b> করুন।\n"
                    f"(বন্ধ করতে চাইলে <code>off</code> লিখে পাঠান)",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Backup DB":
            try:
                with open(DB_PATH, "rb") as db_f:
                    bot.send_document(
                        message.chat.id,
                        db_f,
                        caption=f"<b>DATABASE BACKUP</b>\nPanel: {get_setting('panel_name')}",
                    )
            except Exception as e:
                bot.send_message(message.chat.id, f"Backup error: {e}")
            return

        if text == "User Lookup":
            user_states[uid] = {"step": "adm_user_lookup"}
            send_styled(
                message.chat.id,
                box("USER LOOKUP & BALANCE CHECK", "ইউজারের <code>USER_ID</code> অথবা <code>@username</code> পাঠান:"),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Ban / Unban User":
            user_states[uid] = {"step": "adm_ban_user"}
            send_styled(
                message.chat.id,
                box(
                    "BAN / UNBAN USER",
                    "Format:\n"
                    "• Ban করতে: <code>ban USER_ID Reason</code> (যেমন: <code>ban 123456789 Spam</code>)\n"
                    "• Unban করতে: <code>unban USER_ID</code> (যেমন: <code>unban 123456789</code>)",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Add Balance":
            user_states[uid] = {"step": "adm_add_bal"}
            send_styled(
                message.chat.id,
                box("ADD BALANCE (BDT)", "Format: <code>USER_ID BDT_AMOUNT</code>\nExample: <code>123456789 500</code>"),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Cut Balance":
            user_states[uid] = {"step": "adm_cut_bal"}
            send_styled(
                message.chat.id,
                box("CUT / DEDUCT BALANCE (BDT)", "Format: <code>USER_ID BDT_AMOUNT</code>\nExample: <code>123456789 50</code>"),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Manage Bot Admins":
            if uid != ADMIN_ID:
                send_styled(message.chat.id, box("SUPER ADMIN ONLY", "শুধুমাত্র মেইন Admin নতুন Bot Admin বানাতে বা সরাতে পারবে।"), keyboard_rows=admin_menu_rows())
                return
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT user_id FROM bot_admins")
                adm_rows = c.fetchall()
            adm_list = "\n".join([f"• <code>{r[0]}</code>" for r in adm_rows]) if adm_rows else "No Sub-Admins yet."
            user_states[uid] = {"step": "adm_manage_admins"}
            send_styled(
                message.chat.id,
                box(
                    "MANAGE BOT ADMINS",
                    f"<b>Current Sub-Admins:</b>\n{adm_list}\n\n"
                    f"Format:\n"
                    f"• Admin দিতে: <code>add USER_ID</code>\n"
                    f"• Admin সরাতে: <code>del USER_ID</code>",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Daily Bonus Setup":
            user_states[uid] = {"step": "adm_daily_bonus"}
            send_styled(
                message.chat.id,
                box(
                    "DAILY BONUS SETUP",
                    f"Current Daily Bonus: <b>{get_setting('daily_bonus_bdt')} BDT</b>\n\n"
                    f"নতুন Daily Bonus পরিমাণ লিখুন (বন্ধ করতে <code>0</code> পাঠান):",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Create Promo":
            user_states[uid] = {"step": "adm_create_promo"}
            send_styled(
                message.chat.id,
                box("CREATE PROMO CODE", "Format: <code>CODE AMOUNT_BDT MAX_USES</code>\nExample: <code>FREE20 20 50</code>"),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Channel Photo":
            user_states[uid] = {"step": "adm_channel_photo"}
            has_pic = "SET" if get_setting("channel_photo_id") else "NOT SET"
            send_styled(
                message.chat.id,
                box(
                    "CHANNEL PHOTO SETUP",
                    f"Current Photo Status: <b>{has_pic}</b>\n\n"
                    f"এখন চ্যানেলের অর্ডার ও ডিপোজিট পোস্টের জন্য একটি <b>Photo</b> এখানে পাঠান।\n"
                    f"(ফটো মুছে ফেলতে চাইলে <code>clear</code> লিখে পাঠান)",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Button Color":
            send_styled(message.chat.id, box("BUTTON COLOR", "Select button color style:"), keyboard_rows=color_menu_rows())
            return

        if text in ("Color: Full Green", "Color: Royal Blue", "Color: Ruby Red"):
            style_map = {"Color: Full Green": "success", "Color: Royal Blue": "primary", "Color: Ruby Red": "danger"}
            set_setting("btn_style", style_map[text])
            send_styled(message.chat.id, box("COLOR UPDATED", f"All buttons updated to: <b>{text}</b>"), keyboard_rows=admin_menu_rows())
            return

        if text == "Sync Services":
            show_loading_bar(message.chat.id, "SCANNING CHEAPEST TON SERVER")
            ok, info = sync_services_from_api()
            send_styled(message.chat.id, box("AUTO CHEAPEST TON SYNC", info), keyboard_rows=admin_menu_rows())
            return

        if text == "API Bal & Stats":
            res = smm_api_request({"action": "balance"})
            bdt_rate = float(get_setting("bdt_per_usd") or 120)
            if "error" not in res and "balance" in res:
                raw_bal = float(res["balance"])
                api_bdt = round(raw_bal * bdt_rate, 2)
                api_bal_txt = f"<b>{api_bdt:.2f} BDT</b> (Panel Raw: {raw_bal} {res.get('currency', '')})"
            else:
                api_bal_txt = f"Error: {res.get('error', 'Unknown')}"

            now_ts = int(time.time())
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM users")
                u_cnt = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM users WHERE banned = 1")
                ban_cnt = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM users WHERE last_active >= ?", (now_ts - 300,))
                live_cnt = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM auto_views WHERE enabled = 1")
                av_cnt = c.fetchone()[0]
                c.execute("SELECT service_id, name, api_rate FROM services ORDER BY api_rate ASC LIMIT 1")
                cheap_row = c.fetchone()
                c.execute("SELECT COUNT(*) FROM orders")
                o_cnt = c.fetchone()[0]
                c.execute("SELECT IFNULL(SUM(amount_bdt), 0) FROM deposits WHERE status = 'Approved'")
                dep_sum = c.fetchone()[0]

            cheap_txt = f"#{cheap_row[0]} {html.escape(cheap_row[1])} (API: {cheap_row[2]})" if cheap_row else "Not synced"
            local_ip = get_local_ip()
            webhook_url = f"http://{local_ip}:{SMS_WEBHOOK_PORT}/?secret={get_setting('sms_secret')}"
            pic_status = "SET" if get_setting("channel_photo_id") else "OFF"
            maint_txt = "ON" if get_setting("maintenance_mode") == "1" else "OFF"
            fjoin_txt = get_setting("force_join_channel") or "OFF"

            send_styled(
                message.chat.id,
                box(
                    "LIVE API BALANCE & STATS",
                    f"SMM API Balance: {api_bal_txt}\n"
                    f"Cheapest TON Server: <b>{cheap_txt}</b>\n"
                    f"Fixed Price / 1K: <b>{get_setting('fixed_rate_1k_bdt')} BDT</b>\n"
                    f"Live Online Users (5m): <b>{live_cnt}</b> / Total: <b>{u_cnt}</b> (Banned: {ban_cnt})\n"
                    f"Active Auto-View Chats: <b>{av_cnt}</b>\n"
                    f"Total Orders: <b>{o_cnt}</b>\n"
                    f"Approved Deposits: <b>{dep_sum:.2f} BDT</b>\n"
                    f"Maintenance: <b>{maint_txt}</b> | Force Join: <code>{fjoin_txt}</code>\n"
                    f"Order/Dep Channel: <code>{get_setting('order_channel_id')}</code> (Photo: {pic_status})\n"
                    f"SMS Channel: <code>{get_setting('sms_channel_id')}</code>\n\n"
                    f"<b>Terminal Local Wi-Fi URL:</b>\n"
                    f"<code>{webhook_url}</code>",
                ),
                keyboard_rows=admin_menu_rows(),
            )
            return

        if text == "Order Channel":
            user_states[uid] = {"step": "adm_order_channel"}
            send_styled(
                message.chat.id,
                box(
                    "ORDER & DEPOSIT CHANNEL",
                    f"Current Channel: <code>{get_setting('order_channel_id')}</code>\n\n"
                    f"বটকে আপনার Order/Deposit Channel-এ Admin করে ওই চ্যানেল থেকে যেকোনো একটি মেসেজ এখানে <b>Forward</b> করুন (অথবা চ্যানেল ID <code>-100...</code> পাঠান):",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Pending Deposits":
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT id, user_id, method, trx_id, amount_bdt FROM deposits WHERE status = 'Pending' ORDER BY id DESC LIMIT 10")
                rows = c.fetchall()
            if not rows:
                send_styled(message.chat.id, box("PENDING DEPOSITS", "No pending deposits."), keyboard_rows=admin_menu_rows())
                return
            for did, d_uid, meth, trx, bdt in rows:
                send_styled(
                    message.chat.id,
                    f"<b>Deposit #{did}</b> | User: <code>{d_uid}</code>\n{meth} | <b>{bdt:.2f} BDT</b> | TrxID: <code>{trx}</code>",
                    inline_rows=[[
                        {"text": "Approve", "callback_data": f"dep_ok_{did}", "style": "success"},
                        {"text": "Reject", "callback_data": f"dep_no_{did}", "style": "danger"},
                    ]],
                )
            return

        if text == "Change API":
            if uid != ADMIN_ID:
                send_styled(message.chat.id, box("SUPER ADMIN ONLY", "শুধুমাত্র মেইন Admin API পরিবর্তন করতে পারবে।"), keyboard_rows=admin_menu_rows())
                return
            user_states[uid] = {"step": "adm_api_url"}
            send_styled(
                message.chat.id,
                box("UPDATE SMM API", f"Current URL: <code>{get_setting('smm_api_url')}</code>\n\nSend new <b>SMM API URL</b>:"),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Price & Keywords":
            user_states[uid] = {"step": "adm_fixed_1k"}
            send_styled(
                message.chat.id,
                box("FIXED 1K PRICE & KEYWORDS", f"Current Fixed Price / 1K: <b>{get_setting('fixed_rate_1k_bdt')} BDT</b>\nSend new Fixed Price per 1K in BDT (Example: <code>10</code>):"),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Payment Setup":
            user_states[uid] = {"step": "adm_bkash"}
            send_styled(
                message.chat.id,
                box(
                    "PAYMENT SETUP",
                    f"Current bKash: <code>{get_setting('bkash_number')}</code>\n"
                    f"Current Nagad: <code>{get_setting('nagad_number')}</code>\n"
                    f"Current TON Wallet: <code>{get_setting('ton_wallet')}</code>\n\n"
                    f"Send new <b>bKash Number</b>:",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        if text == "Broadcast":
            user_states[uid] = {"step": "adm_broadcast"}
            send_styled(
                message.chat.id,
                box("BROADCAST (PREMIUM EMOJI SUPPORTED)", "সব ইউজারের জন্য মেসেজ লিখুন (Premium Emoji দিলে তা অক্ষত থাকবে):"),
                keyboard_rows=cancel_rows(),
            )
            return

    # ---------- MULTI-STEP FLOWS ----------
    st = user_states.get(uid)
    if not st:
        send_styled(message.chat.id, box("MAIN MENU", "নিচের মেনু থেকে বাটন সিলেক্ট করুন:"), keyboard_rows=main_menu_rows())
        return

    step = st["step"]

    # SUPPORT TICKET FLOW
    if step == "user_ticket":
        user_states.pop(uid, None)
        msg_html = entities_to_html(raw_text, message.entities)
        uname = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "No Username"
        ticket_txt = box(
            "NEW SUPPORT TICKET",
            f"From: <b>{html.escape(message.from_user.first_name or 'User')}</b> ({uname})\n"
            f"User ID: <code>{uid}</code>\n\n"
            f"<b>Message:</b>\n{msg_html}",
        )
        send_styled(
            ADMIN_ID,
            ticket_txt,
            inline_rows=[[{"text": "Reply User", "callback_data": f"adm_reply_{uid}", "style": "primary"}]],
        )
        send_styled(
            message.chat.id,
            box("TICKET SENT", "আপনার মেসেজটি Admin-এর কাছে পাঠানো হয়েছে! শীঘ্রই উত্তর পাবেন।"),
            keyboard_rows=main_menu_rows(),
        )
        return

    # AUTO VIEW FLOWS
    if step == "av_add_chat":
        chat, err = resolve_chat_from_input(message, raw_text)
        if err:
            bot.send_message(message.chat.id, err)
            return

        if chat.type not in ("channel", "supergroup", "group"):
            bot.send_message(message.chat.id, "শুধুমাত্র Channel বা Group যুক্ত করা যাবে।")
            return

        if not getattr(chat, "username", None) and not str(chat.id).startswith("-100"):
            bot.send_message(
                message.chat.id,
                "এই প্রাইভেট Basic Group-এ পোস্ট লিংক তৈরি হয় না। দয়া করে Group-কে Supergroup/Public করুন অথবা Channel ব্যবহার করুন।",
            )
            return

        if not is_bot_admin(chat.id):
            send_styled(
                message.chat.id,
                box(
                    "ADMIN NOT FOUND",
                    f"<b>{html.escape(chat.title or str(chat.id))}</b>-এ আমাদের বট <b>Admin</b> নয়!\n\n"
                    f"আগে বটকে ওই Channel/Group-এ <b>Admin</b> করুন, তারপর আবার পাঠান।",
                ),
                keyboard_rows=cancel_rows(),
            )
            return

        u_adm = is_user_chat_admin(chat.id, uid)
        if u_adm is False:
            send_styled(
                message.chat.id,
                box("PERMISSION DENIED", "আপনি ওই Channel/Group-এর Admin নন!"),
                keyboard_rows=auto_view_menu_rows(),
            )
            user_states.pop(uid, None)
            return

        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT id, user_id FROM auto_views WHERE chat_id = ?", (chat.id,))
            existing = c.fetchone()
            if existing and existing[1] != uid and not is_bot_staff(uid):
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("ALREADY LINKED", "এই Channel/Group ইতিমধ্যে অন্য একটি অ্যাকাউন্টে যুক্ত আছে।"),
                    keyboard_rows=auto_view_menu_rows(),
                )
                return

            if existing:
                av_id = existing[0]
                c.execute(
                    "UPDATE auto_views SET chat_title = ?, chat_username = ?, chat_type = ?, enabled = 1 WHERE id = ?",
                    (chat.title or str(chat.id), chat.username or "", chat.type, av_id),
                )
            else:
                c.execute(
                    "INSERT INTO auto_views (user_id, chat_id, chat_title, chat_username, chat_type, bucket, views_per_post, enabled) "
                    "VALUES (?, ?, ?, ?, ?, 'ton_earning', 100, 1)",
                    (uid, chat.id, chat.title or str(chat.id), chat.username or "", chat.type),
                )
                av_id = c.lastrowid
            conn.commit()

        user_states[uid] = {"step": "av_set_qty", "av_id": av_id, "title": chat.title or str(chat.id)}
        send_styled(
            message.chat.id,
            box(
                "CHANNEL VERIFIED (ADMIN OK)",
                f"<b>{html.escape(chat.title or str(chat.id))}</b> সফলভাবে যুক্ত হয়েছে!\n\n"
                f"<b>এখন নিচের বাটনে ক্লিক করে সিলেক্ট করুন প্রতি পোস্টে কতগুলো ভিউ নিবেন:</b>",
            ),
            keyboard_rows=auto_view_qty_rows(),
        )
        return

    if step == "av_select_chat":
        picked = st["chat_map"].get(raw_text) or st["chat_map"].get(text)
        if not picked:
            bot.send_message(message.chat.id, "দয়া করে নিচের বাটন থেকে একটি Channel/Group সিলেক্ট করুন:")
            return

        act = st["target_action"]
        av_id = picked["av_id"]
        title = picked["title"]

        if act == "av_toggle_exec":
            if not picked["enabled"] and not is_bot_admin(picked["cid"]):
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("ADMIN REQUIRED", f"<b>{html.escape(title)}</b>-এ বট Admin নয়! আগে বটকে Admin করুন।"),
                    keyboard_rows=auto_view_menu_rows(),
                )
                return
            new_en = 0 if picked["enabled"] else 1
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("UPDATE auto_views SET enabled = ? WHERE id = ?", (new_en, av_id))
                conn.commit()
            user_states.pop(uid, None)
            send_styled(
                message.chat.id,
                box("AUTO VIEW STATUS", f"<b>{html.escape(title)}</b> এখন <b>{'ON' if new_en else 'OFF'}</b> করা হয়েছে!"),
                keyboard_rows=auto_view_menu_rows(),
            )
            return

        if act == "av_remove_exec":
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("DELETE FROM auto_views WHERE id = ?", (av_id,))
                conn.commit()
            user_states.pop(uid, None)
            send_styled(
                message.chat.id,
                box("REMOVED", f"<b>{html.escape(title)}</b> Auto View তালিকা থেকে মুছে ফেলা হয়েছে।"),
                keyboard_rows=auto_view_menu_rows(),
            )
            return

        if act == "av_pick_qty":
            user_states[uid] = {"step": "av_set_qty", "av_id": av_id, "title": title}
            send_styled(
                message.chat.id,
                box(
                    "CLICK VIEWS PER POST",
                    f"Chat: <b>{html.escape(title)}</b>\nCurrent: <b>{picked['views']} Views</b>\n\nনিচের বাটনে ক্লিক করে ভিউ সিলেক্ট করুন:",
                ),
                keyboard_rows=auto_view_qty_rows(),
            )
            return

        if act == "av_pick_bucket":
            user_states[uid] = {"step": "av_set_bucket", "av_id": av_id, "title": title}
            send_styled(
                message.chat.id,
                box("SELECT VIEW SERVICE", f"Chat: <b>{html.escape(title)}</b>\nসার্ভিস বাটন সিলেক্ট করুন:"),
                keyboard_rows=auto_view_bucket_rows(),
            )
            return

    if step == "av_set_qty":
        m_qty = re.match(r"^(\d+)(?:\s*views)?$", text, re.IGNORECASE)
        if not m_qty:
            bot.send_message(message.chat.id, "নিচের বাটনে ক্লিক করুন (অথবা সংখ্যা লিখুন, যেমন 500):")
            return
        qty = int(m_qty.group(1))
        if qty < 10 or qty > 100000:
            bot.send_message(message.chat.id, "10 থেকে 100000 এর মধ্যে সিলেক্ট করুন:")
            return

        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE auto_views SET views_per_post = ? WHERE id = ? AND user_id = ?", (qty, st["av_id"], uid))
            conn.commit()
        rate_1k = float(get_setting("fixed_rate_1k_bdt") or 10)
        cost_post = (rate_1k / 1000.0) * qty
        title = st["title"]
        user_states.pop(uid, None)
        send_styled(
            message.chat.id,
            box(
                "AUTO VIEW COUNT SAVED",
                f"Chat: <b>{html.escape(title)}</b>\n"
                f"Views Per Post: <b>{qty} Views</b>\n"
                f"Cost Per Post: <b>{cost_post:.2f} BDT</b>\n\n"
                f"এখন থেকে প্রতিটি নতুন পোস্টে অটোমেটিক <b>{qty} ভিউ</b> যাবে!",
            ),
            keyboard_rows=auto_view_menu_rows(),
        )
        return

    if step == "av_set_bucket":
        bmap = {"AV: TON EARNING": "ton_earning", "AV: CPM TON": "cpm_ton", "AV: HIGH CPM": "high_cpm"}
        bkt = bmap.get(text)
        if not bkt:
            bot.send_message(message.chat.id, "নিচের বাটন থেকে সার্ভিস সিলেক্ট করুন:")
            return
        with get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE auto_views SET bucket = ? WHERE id = ? AND user_id = ?", (bkt, st["av_id"], uid))
            conn.commit()
        title = st["title"]
        user_states.pop(uid, None)
        send_styled(
            message.chat.id,
            box("SERVICE UPDATED", f"Chat: <b>{html.escape(title)}</b>\nService: <b>{bkt.replace('_', ' ').upper()}</b>"),
            keyboard_rows=auto_view_menu_rows(),
        )
        return

    if step == "redeem_promo":
        code = text.upper()
        with balance_lock:
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT amount_bdt, max_uses, used_count FROM promo_codes WHERE code = ?", (code,))
                prow = c.fetchone()
                if not prow:
                    user_states.pop(uid, None)
                    send_styled(message.chat.id, box("INVALID CODE", "এই Promo Code টি সঠিক নয়।"), keyboard_rows=main_menu_rows())
                    return
                amt, max_u, used_u = float(prow[0]), int(prow[1]), int(prow[2])
                if used_u >= max_u:
                    user_states.pop(uid, None)
                    send_styled(message.chat.id, box("EXPIRED", "এই Promo Code এর লিমিট শেষ হয়ে গেছে।"), keyboard_rows=main_menu_rows())
                    return
                c.execute("SELECT 1 FROM promo_uses WHERE code = ? AND user_id = ?", (code, uid))
                if c.fetchone():
                    user_states.pop(uid, None)
                    send_styled(message.chat.id, box("ALREADY USED", "আপনি ইতিমধ্যে এই কোডটি ব্যবহার করেছেন।"), keyboard_rows=main_menu_rows())
                    return
                c.execute("INSERT INTO promo_uses (code, user_id) VALUES (?, ?)", (code, uid))
                c.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?", (code,))
                c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amt, uid))
                conn.commit()
        user_states.pop(uid, None)
        new_bal = get_user_data(uid)["balance"]
        send_styled(
            message.chat.id,
            box("PROMO REDEEMED", f"Code: <code>{code}</code>\nCredited: <b>+{amt:.2f} BDT</b>\nNew Balance: <b>{new_bal:.2f} BDT</b>"),
            keyboard_rows=main_menu_rows(),
        )
        return

    if step == "transfer_bal":
        try:
            t_uid_s, amt_s = text.split()
            t_uid = int(t_uid_s)
            amt = round(float(amt_s), 2)
            if t_uid == uid or amt < 5:
                bot.send_message(message.chat.id, "সর্বনিম্ন 5 BDT এবং অন্য ইউজার ID দিন:")
                return
        except Exception:
            bot.send_message(message.chat.id, "Format: <code>USER_ID AMOUNT</code> (Example: <code>123456789 50</code>)")
            return

        t_banned, _ = is_user_banned(t_uid)
        if t_banned:
            bot.send_message(message.chat.id, "এই ইউজার অ্যাকাউন্ট ব্যান করা আছে।")
            return

        with balance_lock:
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT user_id FROM users WHERE user_id = ?", (t_uid,))
                if not c.fetchone():
                    bot.send_message(message.chat.id, "এই User ID বটে পাওয়া যায়নি।")
                    return
                c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?", (amt, uid, amt))
                if c.rowcount == 0:
                    user_states.pop(uid, None)
                    send_styled(message.chat.id, box("INSUFFICIENT BALANCE", "আপনার পর্যাপ্ত ব্যালেন্স নেই।"), keyboard_rows=main_menu_rows())
                    return
                c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amt, t_uid))
                conn.commit()
        user_states.pop(uid, None)
        send_styled(
            message.chat.id,
            box("TRANSFER SUCCESS", f"Sent <b>{amt:.2f} BDT</b> to <code>{t_uid}</code>\nRemaining Balance: <b>{get_user_data(uid)['balance']:.2f} BDT</b>"),
            keyboard_rows=main_menu_rows(),
        )
        try:
            send_styled(t_uid, box("BALANCE RECEIVED", f"User <code>{uid}</code> sent you <b>+{amt:.2f} BDT</b>!"))
        except Exception:
            pass
        return

    if step == "pick_service":
        srv = st["service_map"].get(raw_text) or st["service_map"].get(text)
        if not srv:
            bot.send_message(message.chat.id, "দয়া করে নিচের মেনু বার থেকে একটি সার্ভিস বাটনে ক্লিক করুন:")
            return
        user_states[uid] = {
            "step": "order_link",
            "sid": srv["sid"],
            "name": srv["name"],
            "bucket": srv["bucket"],
            "rate_bdt": srv["rate_bdt"],
            "min": srv["min"],
            "max": srv["max"],
        }
        send_styled(
            message.chat.id,
            box(
                "ENTER TELEGRAM LINK",
                f"Service: <b>{html.escape(srv['name'])}</b>\n"
                f"Price: <b>{srv['rate_bdt']:.2f} BDT / 1K</b>\n\n"
                f"এখন আপনার Telegram লিংক পাঠান:",
            ),
            keyboard_rows=cancel_rows(),
        )
        return

    if step == "order_link":
        st["link"] = raw_text
        st["step"] = "order_qty"
        send_styled(
            message.chat.id,
            box(
                "SELECT QUANTITY",
                f"Service: <b>{html.escape(st['name'])}</b>\n"
                f"Price: <b>{st['rate_bdt']:.2f} BDT / 1K</b>\n"
                f"Min: <b>{st['min']}</b> | Max: <b>{st['max']}</b>\n\n"
                f"নিচের মেনু বার থেকে পরিমাণ সিলেক্ট করুন অথবা লিখে পাঠান:",
            ),
            keyboard_rows=qty_menu_rows(st["min"], st["max"]),
        )
        return

    if step == "order_qty":
        qty_str = re.sub(r"[^\d]", "", text) if text.isdigit() or re.search(r"\d+$", text) else ""
        if not text.isdigit():
            if qty_str and int(qty_str) in (st["min"], 100, 500, 1000, 2000, 5000, 10000):
                qty = int(qty_str)
            else:
                bot.send_message(message.chat.id, "সংখ্যায় Quantity লিখুন বা নিচের বাটনে ক্লিক করুন:")
                return
        else:
            qty = int(text)

        if qty < st["min"] or qty > st["max"]:
            bot.send_message(message.chat.id, f"Quantity অবশ্যই {st['min']} থেকে {st['max']} এর মধ্যে হতে হবে:")
            return
        charge_bdt = round((st["rate_bdt"] / 1000.0) * qty, 2)

        if not try_deduct_for_order(uid, charge_bdt, qty):
            u_bal = get_user_data(uid)["balance"]
            user_states.pop(uid, None)
            send_styled(
                message.chat.id,
                box("INSUFFICIENT BALANCE", f"প্রয়োজন: <b>{charge_bdt:.2f} BDT</b>\nআপনার ব্যালেন্স: <b>{u_bal:.2f} BDT</b>"),
                keyboard_rows=main_menu_rows(),
            )
            return

        show_loading_bar(message.chat.id, "PLACING YOUR ORDER")

        res = smm_api_request({"action": "add", "service": st["sid"], "link": st["link"], "quantity": qty})
        user_states.pop(uid, None)
        if isinstance(res, dict) and "order" in res:
            oid = int(res["order"])
            with get_conn() as conn:
                c = conn.cursor()
                c.execute(
                    "INSERT INTO orders (user_id, api_order_id, service_id, service_name, bucket, link, quantity, charge_bdt, status, is_auto) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Processing', 0)",
                    (uid, oid, st["sid"], st["name"], st["bucket"], st["link"], qty, charge_bdt),
                )
                conn.commit()

            post_to_order_channel(oid, st["bucket"], st["name"], qty, charge_bdt, uid, is_auto=False)
            rem_bal = get_user_data(uid)["balance"]
            send_styled(
                message.chat.id,
                box(
                    "ORDER PLACED SUCCESSFULLY",
                    f"Order ID: <b>#{oid}</b>\n"
                    f"Service: <b>{html.escape(st['name'])}</b>\n"
                    f"Quantity: <b>{qty}</b>\n"
                    f"Charge: <b>{charge_bdt:.2f} BDT</b>\n"
                    f"Remaining Balance: <b>{rem_bal:.2f} BDT</b>",
                ),
                keyboard_rows=main_menu_rows(),
            )
        else:
            refund_order_deduction(uid, charge_bdt, qty)
            send_styled(
                message.chat.id,
                box("ORDER FAILED", f"API Error: {res.get('error') if isinstance(res, dict) else res}"),
                keyboard_rows=main_menu_rows(),
            )
        return

    if step == "dep_amount":
        try:
            amt = float(text)
            min_bdt = float(get_setting("min_deposit_bdt") or 50)
            if amt < min_bdt:
                bot.send_message(message.chat.id, f"Minimum deposit is {min_bdt:.0f} BDT:")
                return
            st["amount_bdt"] = round(amt, 2)
            st["step"] = "dep_trx"
            bot.send_message(message.chat.id, f"এখন আপনার <b>{st['method']} Transaction ID (TrxID)</b> পাঠান:")
        except ValueError:
            bot.send_message(message.chat.id, "সঠিক সংখ্যায় টাকা লিখুন (যেমন: 500):")
        return

    if step == "dep_trx":
        trx_id = text.upper()
        method = st["method"]
        amt_bdt = st["amount_bdt"]

        show_loading_bar(message.chat.id, f"VERIFYING {method.upper()} TrxID")

        with get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT id FROM deposits WHERE trx_id = ?", (trx_id,))
            if c.fetchone():
                user_states.pop(uid, None)
                send_styled(message.chat.id, box("ERROR", "This TrxID has already been used!"), keyboard_rows=main_menu_rows())
                return

            c.execute(
                "INSERT INTO deposits (user_id, method, trx_id, amount_bdt, status) VALUES (?, ?, ?, ?, 'Pending')",
                (uid, method, trx_id, amt_bdt),
            )
            dep_id = c.lastrowid
            c.execute("SELECT id, amount FROM incoming_sms WHERE trx_id = ? AND used = 0", (trx_id,))
            sms = c.fetchone()
            if sms:
                c.execute("UPDATE incoming_sms SET used = 1, used_by = ? WHERE id = ?", (uid, sms[0]))
            conn.commit()

        user_states.pop(uid, None)
        if sms:
            approve_deposit(dep_id, actual_bdt=sms[1])
            return

        send_styled(
            message.chat.id,
            box(
                "DEPOSIT SUBMITTED",
                f"Method: <b>{method}</b>\n"
                f"Amount: <b>{amt_bdt:.2f} BDT</b>\n"
                f"TrxID: <code>{trx_id}</code>\n"
                f"Status: <b>Pending Auto Verification</b>\n"
                f"(SMS আসা মাত্রই অটো ব্যালেন্স অ্যাড হয়ে যাবে)",
            ),
            keyboard_rows=main_menu_rows(),
        )
        send_styled(
            ADMIN_ID,
            f"<b>[NEW {method.upper()} DEPOSIT]</b>\nUser: <code>{uid}</code>\nAmount: <b>{amt_bdt:.2f} BDT</b>\nTrxID: <code>{trx_id}</code>",
            inline_rows=[[
                {"text": "Approve", "callback_data": f"dep_ok_{dep_id}", "style": "success"},
                {"text": "Reject", "callback_data": f"dep_no_{dep_id}", "style": "danger"},
            ]],
        )
        return

    if is_bot_staff(uid):
        # Set Button Premium Emoji (Admin + Owner)
        if step == "adm_set_btn_emoji":
            bkey = st["btn_key"]
            if raw_text.lower() == "clear":
                set_button_emoji(bkey, "", "")
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("EMOJI CLEARED", f"<b>{html.escape(bkey)}</b> বাটনের ইমোজি মুছে ফেলা হয়েছে।"),
                    keyboard_rows=admin_menu_rows(),
                )
                return

            eid, fb = extract_custom_emoji_from_message(message)
            if eid:
                set_button_emoji(bkey, eid, fb)
            elif raw_text.isdigit() and len(raw_text) >= 10:
                set_button_emoji(bkey, raw_text, "⭐")
                eid, fb = raw_text, "⭐"
            elif 1 <= len(raw_text) <= 8:
                set_button_emoji(bkey, "", raw_text)
                eid, fb = "", raw_text
            else:
                bot.send_message(message.chat.id, "দয়া করে একটি <b>Premium Emoji</b> (বা সাধারণ Emoji / Emoji ID) পাঠান অথবা <code>clear</code> লিখুন:")
                return

            user_states.pop(uid, None)
            preview = f'<tg-emoji emoji-id="{eid}">{html.escape(fb)}</tg-emoji>' if eid else html.escape(fb)
            send_styled(
                message.chat.id,
                box(
                    "BUTTON EMOJI SAVED",
                    f"Button: <b>{html.escape(bkey)}</b>\n"
                    f"Emoji: {preview}\n"
                    f"Custom ID: <code>{eid or 'Fallback Mode'}</code>",
                ),
                keyboard_rows=admin_menu_rows(),
            )
            send_styled(
                message.chat.id,
                "আরও বাটনে ইমোজি সেট করতে নিচের লিস্টে ক্লিক করুন:",
                inline_rows=build_button_emoji_picker_inline(),
            )
            return

        if step == "adm_header_emoji":
            if raw_text.lower() == "clear":
                set_setting("header_emoji_id", "")
                set_setting("header_emoji_fb", "")
                user_states.pop(uid, None)
                send_styled(message.chat.id, box("HEADER EMOJI CLEARED", "Header emoji removed!"), keyboard_rows=admin_menu_rows())
                return
            eid, fb = extract_custom_emoji_from_message(message)
            if eid:
                set_setting("header_emoji_id", eid)
                set_setting("header_emoji_fb", fb)
            elif raw_text.isdigit() and len(raw_text) >= 10:
                set_setting("header_emoji_id", raw_text)
                set_setting("header_emoji_fb", "⭐")
            elif 1 <= len(raw_text) <= 8:
                set_setting("header_emoji_id", "")
                set_setting("header_emoji_fb", raw_text)
            else:
                bot.send_message(message.chat.id, "একটি Premium Emoji বা সাধারণ Emoji পাঠান (মুছতে <code>clear</code>):")
                return
            user_states.pop(uid, None)
            send_styled(message.chat.id, box("HEADER EMOJI SAVED", "সব মেসেজ টাইটেলে প্রিমিয়াম ইমোজি যুক্ত হয়েছে!"), keyboard_rows=admin_menu_rows())
            return

        if step == "adm_force_join":
            if raw_text.lower() == "off":
                set_setting("force_join_channel", "")
                set_setting("force_join_link", "")
                user_states.pop(uid, None)
                send_styled(message.chat.id, box("FORCE JOIN OFF", "Force Join বন্ধ করা হয়েছে।"), keyboard_rows=admin_menu_rows())
                return
            chat, err = resolve_chat_from_input(message, raw_text)
            if err:
                bot.send_message(message.chat.id, err)
                return
            set_setting("force_join_channel", f"@{chat.username}" if getattr(chat, "username", None) else str(chat.id))
            link = f"https://t.me/{chat.username}" if getattr(chat, "username", None) else ""
            set_setting("force_join_link", link)
            user_states.pop(uid, None)
            send_styled(
                message.chat.id,
                box("FORCE JOIN ACTIVATED", f"Channel: <b>{html.escape(chat.title or str(chat.id))}</b>\nID: <code>{chat.id}</code>"),
                keyboard_rows=admin_menu_rows(),
            )
            return

        if step == "adm_reply_ticket":
            t_uid = st["target_uid"]
            user_states.pop(uid, None)
            reply_html = entities_to_html(raw_text, message.entities)
            try:
                send_styled(
                    t_uid,
                    box("ADMIN SUPPORT REPLY", reply_html),
                    keyboard_rows=main_menu_rows(),
                )
                send_styled(message.chat.id, box("REPLY SENT", f"User <code>{t_uid}</code>-কে উত্তর পাঠানো হয়েছে!"), keyboard_rows=admin_menu_rows())
            except Exception as e:
                send_styled(message.chat.id, box("FAILED", f"Error: {e}"), keyboard_rows=admin_menu_rows())
            return

        if step == "adm_user_lookup":
            txt, inline, _ = build_admin_user_card(raw_text)
            user_states.pop(uid, None)
            if not txt:
                send_styled(message.chat.id, box("NOT FOUND", "এই ইউজার ডাটাবেসে পাওয়া যায়নি।"), keyboard_rows=admin_menu_rows())
            else:
                send_styled(message.chat.id, txt, inline_rows=inline)
            return

        if step == "adm_ban_user":
            parts = raw_text.split(maxsplit=2)
            if len(parts) < 2 or parts[0].lower() not in ("ban", "unban") or not parts[1].isdigit():
                bot.send_message(message.chat.id, "Format:\n<code>ban USER_ID Reason</code>\n<code>unban USER_ID</code>")
                return
            act = parts[0].lower()
            t_uid = int(parts[1])
            reason_txt = parts[2] if len(parts) > 2 else "Banned by Admin"
            if t_uid == ADMIN_ID:
                bot.send_message(message.chat.id, "Super Admin-কে ব্যান করা যাবে না!")
                return
            ensure_user(t_uid)
            with get_conn() as conn:
                c = conn.cursor()
                if act == "ban":
                    c.execute("UPDATE users SET banned = 1, ban_reason = ? WHERE user_id = ?", (reason_txt, t_uid))
                    c.execute("UPDATE auto_views SET enabled = 0 WHERE user_id = ?", (t_uid,))
                else:
                    c.execute("UPDATE users SET banned = 0, ban_reason = '' WHERE user_id = ?", (t_uid,))
                conn.commit()
            user_states.pop(uid, None)
            send_styled(
                message.chat.id,
                box("USER STATUS UPDATED", f"User <code>{t_uid}</code> is now <b>{'BANNED' if act == 'ban' else 'UNBANNED'}</b>!"),
                keyboard_rows=admin_menu_rows(),
            )
            try:
                bot.send_message(
                    t_uid,
                    box("ACCOUNT BANNED", f"আপনার অ্যাকাউন্ট ব্যান করা হয়েছে।\nReason: <b>{html.escape(reason_txt)}</b>")
                    if act == "ban"
                    else box("ACCOUNT UNBANNED", "আপনার অ্যাকাউন্ট আনব্যান করা হয়েছে!"),
                )
            except Exception:
                pass
            return

        if step == "adm_cut_bal":
            try:
                t_uid_s, amt_s = raw_text.split()
                t_uid = int(t_uid_s)
                amt = abs(float(amt_s))
                ensure_user(t_uid)
                update_balance(t_uid, -amt)
                rem = get_user_data(t_uid)["balance"]
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("BALANCE DEDUCTED", f"User <code>{t_uid}</code> -= <b>{amt:.2f} BDT</b>\nRemaining Balance: <b>{rem:.2f} BDT</b>"),
                    keyboard_rows=admin_menu_rows(),
                )
                try:
                    bot.send_message(t_uid, box("BALANCE DEDUCTED", f"Admin আপনার ব্যালেন্স থেকে <b>-{amt:.2f} BDT</b> কেটে নিয়েছে।\nCurrent Balance: <b>{rem:.2f} BDT</b>"))
                except Exception:
                    pass
            except Exception:
                bot.send_message(message.chat.id, "Format: <code>USER_ID BDT_AMOUNT</code>")
            return

        if step == "adm_manage_admins" and uid == ADMIN_ID:
            parts = raw_text.split()
            if len(parts) != 2 or parts[0].lower() not in ("add", "del") or not parts[1].isdigit():
                bot.send_message(message.chat.id, "Format:\n<code>add USER_ID</code>\n<code>del USER_ID</code>")
                return
            act, t_uid = parts[0].lower(), int(parts[1])
            if t_uid == ADMIN_ID:
                bot.send_message(message.chat.id, "Super Admin পরিবর্তন করা যাবে না।")
                return
            ensure_user(t_uid)
            with get_conn() as conn:
                c = conn.cursor()
                if act == "add":
                    c.execute("INSERT OR REPLACE INTO bot_admins (user_id, added_by) VALUES (?, ?)", (t_uid, uid))
                else:
                    c.execute("DELETE FROM bot_admins WHERE user_id = ?", (t_uid,))
                conn.commit()
            user_states.pop(uid, None)
            send_styled(
                message.chat.id,
                box("BOT ADMIN UPDATED", f"User <code>{t_uid}</code> <b>{'Added as Bot Sub-Admin' if act == 'add' else 'Removed from Bot Admin'}</b>!"),
                keyboard_rows=admin_menu_rows(),
            )
            try:
                bot.send_message(
                    t_uid,
                    box("BOT ADMIN ACCESS", "আপনাকে বটের Sub-Admin করা হয়েছে! /admin লিখে কন্ট্রোল প্যানেল খুলুন।")
                    if act == "add"
                    else box("BOT ADMIN REMOVED", "আপনার বটের Sub-Admin অ্যাক্সেস সরানো হয়েছে।"),
                )
            except Exception:
                pass
            return

        if step == "adm_daily_bonus":
            try:
                val = round(float(raw_text), 2)
                if val < 0:
                    raise ValueError()
                set_setting("daily_bonus_bdt", val)
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("DAILY BONUS UPDATED", f"Daily Bonus set to: <b>{val:.2f} BDT</b>"),
                    keyboard_rows=admin_menu_rows(),
                )
            except Exception:
                bot.send_message(message.chat.id, "সঠিক সংখ্যা লিখুন (যেমন: <code>1</code> অথবা <code>0</code>):")
            return

        if step == "adm_create_promo":
            try:
                p_code, p_amt, p_max = raw_text.split()
                p_code = p_code.upper()
                p_amt = float(p_amt)
                p_max = int(p_max)
                with get_conn() as conn:
                    c = conn.cursor()
                    c.execute(
                        "INSERT OR REPLACE INTO promo_codes (code, amount_bdt, max_uses, used_count) VALUES (?, ?, ?, 0)",
                        (p_code, p_amt, p_max),
                    )
                    conn.commit()
                user_states.pop(uid, None)
                send_styled(
                    message.chat.id,
                    box("PROMO CREATED", f"Code: <code>{p_code}</code>\nReward: <b>{p_amt:.2f} BDT</b>\nMax Uses: <b>{p_max}</b>"),
                    keyboard_rows=admin_menu_rows(),
                )
            except Exception:
                bot.send_message(message.chat.id, "Format: <code>CODE AMOUNT_BDT MAX_USES</code>\nExample: <code>FREE20 20 50</code>")
            return

        if step == "adm_channel_photo":
            if raw_text.lower() == "clear":
                set_setting("channel_photo_id", "")
                user_states.pop(uid, None)
                send_styled(message.chat.id, box("PHOTO REMOVED", "Channel photo cleared!"), keyboard_rows=admin_menu_rows())
            else:
                bot.send_message(message.chat.id, "দয়া করে একটি <b>Photo</b> পাঠান (অথবা মুছতে <code>clear</code> লিখুন):")
            return

        if step == "adm_order_channel":
            set_setting("order_channel_id", raw_text)
            user_states.pop(uid, None)
            send_styled(message.chat.id, box("ORDER & DEPOSIT CHANNEL SAVED", f"Channel ID: <code>{raw_text}</code>"), keyboard_rows=admin_menu_rows())
            return

        if step == "adm_api_url" and uid == ADMIN_ID:
            st["url"] = raw_text
            st["step"] = "adm_api_key"
            bot.send_message(message.chat.id, "Send new <b>SMM API Key</b>:")
            return

        if step == "adm_api_key" and uid == ADMIN_ID:
            set_setting("smm_api_url", st["url"])
            set_setting("smm_api_key", raw_text)
            user_states.pop(uid, None)
            ok, msg = sync_services_from_api()
            send_styled(message.chat.id, box("API UPDATED", f"API Saved!\n{msg}"), keyboard_rows=admin_menu_rows())
            return

        if step == "adm_fixed_1k":
            set_setting("fixed_rate_1k_bdt", raw_text)
            st["step"] = "adm_kw_ton"
            bot.send_message(message.chat.id, f"Current TON EARNING keywords:\n<code>{get_setting('kw_ton_earning')}</code>\nSend new keywords:")
            return

        if step == "adm_kw_ton":
            set_setting("kw_ton_earning", raw_text)
            st["step"] = "adm_kw_cpm"
            bot.send_message(message.chat.id, f"Current CPM TON keywords:\n<code>{get_setting('kw_cpm_ton')}</code>\nSend new keywords:")
            return

        if step == "adm_kw_cpm":
            set_setting("kw_cpm_ton", raw_text)
            st["step"] = "adm_kw_high"
            bot.send_message(message.chat.id, f"Current HIGH CPM keywords:\n<code>{get_setting('kw_high_cpm')}</code>\nSend new keywords:")
            return

        if step == "adm_kw_high":
            set_setting("kw_high_cpm", raw_text)
            user_states.pop(uid, None)
            ok, msg = sync_services_from_api()
            send_styled(message.chat.id, box("UPDATED", msg), keyboard_rows=admin_menu_rows())
            return

        if step == "adm_bkash":
            set_setting("bkash_number", raw_text)
            st["step"] = "adm_nagad"
            bot.send_message(message.chat.id, "Send new <b>Nagad Number</b>:")
            return

        if step == "adm_nagad":
            set_setting("nagad_number", raw_text)
            st["step"] = "adm_ton_wallet"
            bot.send_message(message.chat.id, "Send new <b>TON Wallet Address</b>:")
            return

        if step == "adm_ton_wallet":
            set_setting("ton_wallet", raw_text)
            st["step"] = "adm_ton_bdt"
            bot.send_message(message.chat.id, "1 TON = How many BDT? (Example: <code>660</code>):")
            return

        if step == "adm_ton_bdt":
            set_setting("ton_bdt_rate", raw_text)
            user_states.pop(uid, None)
            send_styled(message.chat.id, box("PAYMENT SAVED", "bKash, Nagad, TON Wallet & Rate updated!"), keyboard_rows=admin_menu_rows())
            return

        if step == "adm_add_bal":
            try:
                t_uid, amt = raw_text.split()
                ensure_user(int(t_uid))
                update_balance(int(t_uid), float(amt))
                new_bal = get_user_data(int(t_uid))["balance"]
                user_states.pop(uid, None)
                send_styled(message.chat.id, box("BALANCE UPDATED", f"User <code>{t_uid}</code> += <b>{float(amt):.2f} BDT</b>\nNew Balance: <b>{new_bal:.2f} BDT</b>"), keyboard_rows=admin_menu_rows())
            except Exception:
                bot.send_message(message.chat.id, "Format: <code>USER_ID BDT_AMOUNT</code>")
            return

        if step == "adm_broadcast":
            user_states.pop(uid, None)
            msg_html = entities_to_html(raw_text, message.entities)
            with get_conn() as conn:
                c = conn.cursor()
                c.execute("SELECT user_id FROM users WHERE banned = 0")
                uids = [r[0] for r in c.fetchall()]
            sent = 0
            for u in uids:
                try:
                    send_styled(u, box("ANNOUNCEMENT", msg_html))
                    sent += 1
                except Exception:
                    pass
            send_styled(message.chat.id, box("BROADCAST DONE", f"Sent to <b>{sent}</b> users."), keyboard_rows=admin_menu_rows())
            return


# ==========================================
# START BOT (24/7 AUTO-RECONNECT)
# ==========================================
if __name__ == "__main__":
    init_db()
    try:
        me = bot.get_me()
        BOT_USERNAME = me.username or ""
        BOT_ID = me.id
    except Exception:
        BOT_USERNAME = ""
        BOT_ID = 0
    try:
        bot.set_my_commands([
            types.BotCommand("start", "Start SMM Bot"),
            types.BotCommand("menu", "Open Menu"),
            types.BotCommand("admin", "Admin Panel"),
        ])
    except Exception:
        pass

    threading.Thread(target=auto_sync_worker, daemon=True).start()
    threading.Thread(target=auto_status_worker, daemon=True).start()
    threading.Thread(target=start_sms_webhook_server, daemon=True).start()
    print(f"Bot running! Webhook: http://{get_local_ip()}:{SMS_WEBHOOK_PORT}/?secret={get_setting('sms_secret')}")

    while True:
        try:
            bot.infinity_polling(
                skip_pending=True,
                timeout=30,
                long_polling_timeout=30,
                allowed_updates=["message", "channel_post", "callback_query", "my_chat_member"],
            )
        except Exception as e:
            print(f"Polling error, retrying in 5s: {e}")
            time.sleep(5)