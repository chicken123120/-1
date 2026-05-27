import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import requests
from gtts import gTTS
import os
import json
from datetime import datetime, timedelta

# =========================
# ТОКЕНЫ (впиши свои)
# =========================
BOT_TOKEN =  os.environ.get"YOUR_BOT_TOKEN"
OPENROUTER_API_KEY =  os.environ.get"YOUR_OPENROUTER_KEY"

bot = telebot.TeleBot(BOT_TOKEN)

# =========================
# ДАННЫЕ
# =========================

chat_histories = {}
twils = {}
group_twils = {}
inventory = {}
duty_users = {}
farm_cooldowns = {}

FARM_COOLDOWN_HOURS = 3
FARM_REWARD = 3

SHOP_ITEMS = {
    "бургер": {"price": 5, "emoji": "🍔"},
    "пицца": {"price": 10, "emoji": "🍕"},
    "кола": {"price": 3, "emoji": "🥤"},
    "машина": {"price": 100, "emoji": "🚗"},
    "яхта": {"price": 500, "emoji": "🛥️"},
    "дом": {"price": 300, "emoji": "🏠"},
}

# =========================
# ТВИЛСЫ
# =========================

def get_twils(user_id):
    return twils.get(user_id, 0)

def add_twils(user_id, amount):
    twils[user_id] = get_twils(user_id) + amount

def get_group_twils(chat_id, user_id):
    return group_twils.get(chat_id, {}).get(user_id, 0)

def add_group_twils(chat_id, user_id, amount):
    if chat_id not in group_twils:
        group_twils[chat_id] = {}
    group_twils[chat_id][user_id] = get_group_twils(chat_id, user_id) + amount

def get_total(chat_id, user_id):
    return get_twils(user_id) + get_group_twils(chat_id, user_id)

def spend(chat_id, user_id, amount):
    group = get_group_twils(chat_id, user_id)

    if group >= amount:
        group_twils[chat_id][user_id] = group - amount
    else:
        group_twils.setdefault(chat_id, {})[user_id] = 0
        twils[user_id] = get_twils(user_id) - (amount - group)

# =========================
# ИИ
# =========================

def ask_ai(chat_id, prompt):
    if chat_id not in chat_histories:
        chat_histories[chat_id] = []

    chat_histories[chat_id].append({"role": "user", "content": prompt})

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }

    data = {
        "model": "openai/gpt-4.1-mini",
        "messages": chat_histories[chat_id]
    }

    r = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers=headers,
        json=data
    )

    res = r.json()

    if "choices" not in res:
        return str(res)

    answer = res["choices"][0]["message"]["content"]

    chat_histories[chat_id].append({"role": "assistant", "content": answer})

    return answer

# =========================
# ЗАВОД (СООБЩЕНИЕ)
# =========================

@bot.message_handler(func=lambda m: m.text and "завод" in m.text.lower())
def zavod(message):
    user = message.from_user
    now = datetime.now()

    if user.id in farm_cooldowns:
        diff = now - farm_cooldowns[user.id]
        if diff < timedelta(hours=FARM_COOLDOWN_HOURS):
            remain = timedelta(hours=FARM_COOLDOWN_HOURS) - diff
            mins = int(remain.total_seconds() // 60)
            bot.reply_to(message, f"⏳ Подожди {mins} минут")
            return

    add_twils(user.id, FARM_REWARD)
    farm_cooldowns[user.id] = now

    bot.reply_to(
        message,
        f"🏭 Ты заработал {FARM_REWARD} твилса\n"
        f"💰 Баланс: {get_twils(user.id)}"
    )

# =========================
# /BALANCE
# =========================

@bot.message_handler(commands=['balance'])
def balance(message):
    user = message.from_user

    bot.reply_to(
        message,
        f"💰 Баланс:\n"
        f"Личные: {get_twils(user.id)}\n"
        f"Групповые: {get_group_twils(message.chat.id, user.id)}\n"
        f"Всего: {get_total(message.chat.id, user.id)}"
    )

# =========================
# /SHOP
# =========================

@bot.message_handler(commands=['shop'])
def shop(message):
    text = "🛒 Магазин\n\n"

    for name, item in SHOP_ITEMS.items():
        text += f"{item['emoji']} {name} — {item['price']}\n"

    bot.reply_to(message, text)

# =========================
# /BUY
# =========================

@bot.message_handler(commands=['buy'])
def buy(message):
    name = message.text.replace("/buy", "").strip().lower()

    if name not in SHOP_ITEMS:
        bot.reply_to(message, "❌ нет такого товара")
        return

    item = SHOP_ITEMS[name]

    if get_total(message.chat.id, message.from_user.id) < item["price"]:
        bot.reply_to(message, "❌ не хватает денег")
        return

    spend(message.chat.id, message.from_user.id, item["price"])

    inventory.setdefault(message.from_user.id, {})
    inventory[message.from_user.id][name] = inventory[message.from_user.id].get(name, 0) + 1

    bot.reply_to(message, f"✅ куплено {item['emoji']} {name}")

# =========================
# /INV
# =========================

@bot.message_handler(commands=['inv'])
def inv(message):
    inv = inventory.get(message.from_user.id, {})

    if not inv:
        bot.reply_to(message, "пусто")
        return

    text = "🎒 инвентарь:\n"

    for k, v in inv.items():
        text += f"{k} x{v}\n"

    bot.reply_to(message, text)

# =========================
# /SAY
# =========================

@bot.message_handler(commands=['say'])
def say(message):
    text = message.text.replace("/say", "").strip()

    if not text:
        return

    file = "voice.mp3"
    gTTS(text=text, lang="ru").save(file)

    with open(file, "rb") as f:
        bot.send_voice(message.chat.id, f)

    os.remove(file)

# =========================
# ДЕЖУРНЫЕ (СООБЩЕНИЕ)
# =========================

@bot.message_handler(commands=['дежурные'])
def duty(message):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✋ Я дежурный", callback_data=f"duty_{message.chat.id}"))

    bot.send_message(message.chat.id, "Нажми кнопку", reply_markup=markup)

@bot.callback_query_handler(func=lambda c: c.data.startswith("duty_"))
def duty_add(call):
    chat_id = call.message.chat.id
    user = call.from_user

    duty_users.setdefault(chat_id, [])

    for d in duty_users[chat_id]:
        if d["id"] == user.id:
            bot.answer_callback_query(call.id, "уже дежурный")
            return

    duty_users[chat_id].append({
        "id": user.id,
        "name": user.first_name,
        "mention": f"<a href='tg://user?id={user.id}'>{user.first_name}</a>"
    })

    bot.answer_callback_query(call.id, "ты дежурный")

@bot.message_handler(commands=['cobranie'])
def call_duty(message):
    chat_id = message.chat.id

    if chat_id not in duty_users or not duty_users[chat_id]:
        bot.reply_to(message, "нет дежурных")
        return

    mentions = " ".join(d["mention"] for d in duty_users[chat_id])

    bot.send_message(chat_id, f"📢 дежурные:\n{mentions}", parse_mode="HTML")

# =========================
# СТАРТ
# =========================

print("Bot started")
bot.infinity_polling()
