import os
import sqlite3
import threading
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
from collections import defaultdict

import telebot
from telebot import types

# =========================
# НАСТРОЙКИ
# =========================

# Рекомендуется хранить токен в переменной окружения BOT_TOKEN
# Если не хочешь env, впиши токен в TOKEN_FALLBACK
TOKEN_FALLBACK = ""  # можно оставить пустым, если используешь BOT_TOKEN

TOKEN = os.getenv("BOT_TOKEN", "").strip() or TOKEN_FALLBACK.strip()
if not TOKEN:
    raise RuntimeError(
        "❌ Не найден BOT_TOKEN. Установи переменную окружения BOT_TOKEN или впиши токен в TOKEN_FALLBACK."
    )

GROUP_ID = -4985980112
IMAGE_PATH = "images"
TZ = ZoneInfo("Europe/Kyiv")
DB_PATH = "stats.db"

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

# =========================
# ЦЕНЫ
# =========================
PRICES = {
    "Помидоры": 4500,
    "Огурцы": 4200,
    "Тыквы": 11500,
    "Баклажаны": 9500,
    "Кукуруза": 8000,
    "Картофель": 5000,
    "Лук": 9500,
    "Морковь": 5500,
    "Свекла": 6500,
    "Редиска": 4200,
    "Перец": 6500,
    "Капуста": 6500,
    "Арбуз": 9500,
    "Чеснок": 6500,
    "Белый виноград": 4300,
    "Темно-синий виноград": 4800,
    "Розовый виноград": 4700
}

# =========================
# ДАННЫЕ ПОЛЬЗОВАТЕЛЕЙ (сессия в памяти)
# =========================
user_data = defaultdict(lambda: {"operation": None, "items": [], "current": None})

# =========================
# SQLITE: статистика по неделям
# =========================
def get_week_id(dt=None) -> str:
    dt = dt or datetime.now(TZ)
    iso = dt.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"

def init_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS weekly_stats (
            week_id TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            username TEXT,
            total_qty INTEGER NOT NULL DEFAULT 0,
            total_sum INTEGER NOT NULL DEFAULT 0,
            orders_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (week_id, user_id)
        )
    """)
    con.commit()
    con.close()

def add_weekly_stat(user_id: int, username: str, qty: int, summ: int):
    week_id = get_week_id()
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        INSERT INTO weekly_stats (week_id, user_id, username, total_qty, total_sum, orders_count)
        VALUES (?, ?, ?, ?, ?, 1)
        ON CONFLICT(week_id, user_id) DO UPDATE SET
            username = excluded.username,
            total_qty = total_qty + excluded.total_qty,
            total_sum = total_sum + excluded.total_sum,
            orders_count = orders_count + 1
    """, (week_id, user_id, username, qty, summ))
    con.commit()
    con.close()

def get_top_week(limit=10):
    week_id = get_week_id()
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        SELECT username, user_id, total_qty, total_sum, orders_count
        FROM weekly_stats
        WHERE week_id = ?
        ORDER BY total_sum DESC
        LIMIT ?
    """, (week_id, limit))
    rows = cur.fetchall()
    con.close()
    return week_id, rows

def get_all_week():
    week_id = get_week_id()
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        SELECT username, user_id, total_qty, total_sum, orders_count
        FROM weekly_stats
        WHERE week_id = ?
        ORDER BY total_sum DESC
    """, (week_id,))
    rows = cur.fetchall()
    con.close()
    return week_id, rows

def get_me_week(user_id: int):
    week_id = get_week_id()
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        SELECT username, total_qty, total_sum, orders_count
        FROM weekly_stats
        WHERE week_id = ? AND user_id = ?
    """, (week_id, user_id))
    row = cur.fetchone()
    con.close()
    return week_id, row

def format_name(username: str, user_id: int) -> str:
    if username and not str(username).startswith("id"):
        return f"@{username}"
    return f"id{user_id}"

def send_long(chat_id: int, text: str):
    chunk_size = 3800
    for i in range(0, len(text), chunk_size):
        bot.send_message(chat_id, text[i:i + chunk_size])

# =========================
# /start
# =========================
@bot.message_handler(commands=["start"])
def start(message):
    if message.chat.type != "private":
        return

    chat_id = message.chat.id
    user_data[chat_id] = {"operation": None, "items": [], "current": None}

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("💰 PAY", "🔄 TRADE")
    bot.send_message(chat_id, "Выберите тип операции:", reply_markup=kb)

# =========================
# Выбор PAY/TRADE
# =========================
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text in ["💰 PAY", "🔄 TRADE"])
def choose_operation(message):
    chat_id = message.chat.id
    user_data[chat_id]["operation"] = "PAY" if message.text == "💰 PAY" else "TRADE"

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for crop in PRICES:
        kb.add(crop)
    kb.add("✅ Завершить")

    bot.send_message(
        chat_id,
        f"Вы выбрали <b>{message.text}</b>. Теперь выберите урожай:",
        reply_markup=kb
    )

# =========================
# Выбор урожая с фото
# =========================
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text in PRICES)
def choose_crop(message):
    chat_id = message.chat.id
    crop = message.text
    user_data[chat_id]["current"] = crop
    price = PRICES[crop]

    photo_jpg = os.path.join(IMAGE_PATH, f"{crop}.jpg")
    photo_png = os.path.join(IMAGE_PATH, f"{crop}.png")
    photo_path = photo_jpg if os.path.exists(photo_jpg) else (photo_png if os.path.exists(photo_png) else None)

    if photo_path:
        with open(photo_path, "rb") as photo:
            bot.send_photo(chat_id, photo, caption=f"📦 {crop}\n💰 Цена: {price}\nВведите количество:")
    else:
        bot.send_message(chat_id, f"📦 {crop}\n💰 Цена: {price}\nВведите количество:")

# =========================
# Ввод количества
# =========================
@bot.message_handler(func=lambda m: (
    m.chat.type == "private"
    and m.chat.id in user_data
    and user_data[m.chat.id]["current"]
    and m.text
    and m.text.isdigit()
))
def amount(message):
    chat_id = message.chat.id
    crop = user_data[chat_id]["current"]
    if not crop:
        return

    qty = int(message.text)
    if qty <= 0:
        bot.send_message(chat_id, "❌ Количество должно быть больше 0")
        return

    price = PRICES[crop]
    user_data[chat_id]["items"].append({
        "crop": crop,
        "amount": qty,
        "price": price
    })
    user_data[chat_id]["current"] = None
    bot.send_message(chat_id, f"✅ {crop} добавлено")

# =========================
# Завершение заказа
# =========================
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text == "✅ Завершить")
def finish(message):
    chat_id = message.chat.id
    data = user_data.get(chat_id)

    if not data or not data["items"]:
        bot.send_message(chat_id, "Вы ничего не выбрали")
        return

    total = 0
    username = message.from_user.username
    header_user = f"@{username}" if username else f"id{message.from_user.id}"

    text = "📥 Новая заявка:\n\n"
    text += f"👤 Пользователь: {header_user}\n\n"

    for item in data["items"]:
        s = item["amount"] * item["price"]
        total += s
        text += f"🌱 {item['crop']} — {item['amount']} × {item['price']} = {s}\n"

    text += f"\n💲 Итого: {total}\n"

    if data["operation"] == "PAY":
        full_pay = total // 50000
        remainder = total % 50000
        pay_text = f"{full_pay} × 50к" if remainder == 0 else f"{full_pay} × 50к + {remainder}"
        text += f"💳 PAY — {pay_text}"
    else:
        text += "💳 TRADE"

    total_qty = sum(i["amount"] for i in data["items"])
    uname_for_db = username or f"id{message.from_user.id}"
    add_weekly_stat(message.from_user.id, uname_for_db, total_qty, total)

    try:
        bot.send_message(GROUP_ID, text)
        bot.send_message(chat_id, "✅ Заявка отправлена")
    except Exception as e:
        bot.send_message(chat_id, f"❌ Не удалось отправить в группу:\n{e}")

    user_data[chat_id] = {"operation": None, "items": [], "current": None}

# =========================
# /top — топ 10 недели
# =========================
@bot.message_handler(commands=["top"])
def top_week(message):
    week_id, rows = get_top_week(limit=10)

    if not rows:
        bot.send_message(message.chat.id, f"📊 Топ за неделю {week_id}\n\nПока нет заявок.")
        return

    text = f"📊 Топ за неделю {week_id}\n\n"
    for idx, (username, user_id, qty, summ, orders) in enumerate(rows, start=1):
        name = format_name(username, user_id)
        text += f"{idx}) {name} — 🧺 {qty} шт, 💰 {summ}, 🧾 {orders} заявок\n"

    bot.send_message(message.chat.id, text)

# =========================
# /all — все за неделю
# =========================
@bot.message_handler(commands=["all"])
def all_week(message):
    week_id, rows = get_all_week()

    if not rows:
        bot.send_message(message.chat.id, f"📊 Все за неделю {week_id}\n\nПока нет заявок.")
        return

    text = f"📊 Все за неделю {week_id} (всего: {len(rows)})\n\n"
    for idx, (username, user_id, qty, summ, orders) in enumerate(rows, start=1):
        name = format_name(username, user_id)
        text += f"{idx}) {name} — 🧺 {qty} шт, 💰 {summ}, 🧾 {orders}\n"

    send_long(message.chat.id, text)

# =========================
# /me — личная статистика
# =========================
@bot.message_handler(commands=["me"])
def me_week(message):
    week_id, row = get_me_week(message.from_user.id)
    if not row:
        bot.send_message(message.chat.id, f"📌 За неделю {week_id} у тебя пока нет заявок.")
        return

    username, qty, summ, orders = row
    name = format_name(username, message.from_user.id)
    bot.send_message(
        message.chat.id,
        f"📌 Твоя статистика за {week_id}\n\n{name}\n🧺 {qty} шт\n💰 {summ}\n🧾 {orders} заявок"
    )

# =========================
# Авто-итоги недели в группу
# =========================
def seconds_until_next_monday_0005():
    now = datetime.now(TZ)
    days_ahead = (0 - now.weekday()) % 7
    target_date = now.date() + timedelta(days=days_ahead)
    target_dt = datetime.combine(target_date, time(0, 5), tzinfo=TZ)

    if now >= target_dt:
        target_dt = target_dt + timedelta(days=7)

    return max(1, int((target_dt - now).total_seconds()))

def weekly_top_broadcast():
    try:
        week_id, rows = get_top_week(limit=10)

        if not rows:
            bot.send_message(GROUP_ID, f"📊 Итоги недели {week_id}\n\nНет заявок за неделю.")
        else:
            text = f"📊 Итоги недели {week_id} (TOP 10)\n\n"
            for idx, (username, user_id, qty, summ, orders) in enumerate(rows, start=1):
                name = format_name(username, user_id)
                text += f"{idx}) {name} — 🧺 {qty} шт, 💰 {summ}, 🧾 {orders}\n"
            bot.send_message(GROUP_ID, text)

    except Exception as e:
        print(f"weekly_top_broadcast error: {e}")
    finally:
        threading.Timer(seconds_until_next_monday_0005(), weekly_top_broadcast).start()

# =========================
# Любой другой ввод
# =========================
@bot.message_handler(func=lambda m: m.chat.type == "private")
def unknown(message):
    bot.send_message(message.chat.id, "❌ Используйте кнопки для выбора операции и урожая.")

# =========================
# ЗАПУСК
# =========================
if __name__ == "__main__":
    init_db()
    threading.Timer(seconds_until_next_monday_0005(), weekly_top_broadcast).start()

    print("BOT STARTED")
    bot.infinity_polling(skip_pending=True)