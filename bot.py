import json
import os
import threading
from flask import Flask
import telebot
from telebot import types

TOKEN = "9112311455:AAHw5Kr8Qoo7OAGeA5Xvz9GNR3rCW9plMDk"

TOPIC_116 = 3
TOPIC_117 = 2

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "platoons.json")
bot = telebot.TeleBot(TOKEN)

app = Flask(__name__)

@app.route("/")
def index():
    return "Bot is running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"116": [], "117": []}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)

def is_real_admin(chat_id, user_id):
    try:
        member = bot.get_chat_member(chat_id, user_id)
        if member.status == "creator":
            return True
        if member.status == "administrator":
            return any([
                member.can_delete_messages,
                member.can_restrict_members,
                member.can_promote_members,
                member.can_change_info,
                member.can_invite_users,
                member.can_pin_messages,
                member.can_manage_topics
            ])
        return False
    except Exception:
        return False

def sync_from_badges(chat_id):
    data = load_data()
    changed = False
    try:
        admins = bot.get_chat_administrators(chat_id)
        for member in admins:
            title = (member.custom_title or "").strip().lower()
            uid = member.user.id
            if title == "116 взвод" and uid not in data["116"]:
                data["116"].append(uid)
                changed = True
            elif title == "117 взвод" and uid not in data["117"]:
                data["117"].append(uid)
                changed = True
        if changed:
            save_data(data)
    except Exception:
        pass
    return data

def set_platoon_badge(chat_id, user_id, title):
    try:
        bot.promote_chat_member(
            chat_id,
            user_id,
            can_manage_chat=True,
            can_delete_messages=False,
            can_manage_video_chats=False,
            can_restrict_members=False,
            can_promote_members=False,
            can_change_info=False,
            can_invite_users=False,
            can_pin_messages=False,
            can_manage_topics=False
        )
        bot.set_chat_administrator_custom_title(chat_id, user_id, title)
    except Exception:
        pass

def remove_platoon_badge(chat_id, user_id):
    try:
        bot.promote_chat_member(
            chat_id,
            user_id,
            can_manage_chat=False,
            can_delete_messages=False,
            can_manage_video_chats=False,
            can_restrict_members=False,
            can_promote_members=False,
            can_change_info=False,
            can_invite_users=False,
            can_pin_messages=False,
            can_manage_topics=False
        )
    except Exception:
        pass

def delete_later(chat_id, message_id, delay=30.0):
    def _del():
        try:
            bot.delete_message(chat_id, message_id)
        except Exception:
            pass
    threading.Timer(delay, _del).start()

@bot.message_handler(commands=["vzvody"])
def send_menu(message):
    if message.chat.type not in ["group", "supergroup"]:
        return
    sync_from_badges(message.chat.id)
    markup = types.InlineKeyboardMarkup()
    btn1 = types.InlineKeyboardButton("116 взвод", callback_data="join_116")
    btn2 = types.InlineKeyboardButton("117 взвод", callback_data="join_117")
    markup.add(btn1, btn2)
    bot.send_message(
        message.chat.id,
        "Выберите свой взвод",
        message_thread_id=message.message_thread_id,
        reply_markup=markup
    )

@bot.message_handler(commands=["spisok"])
def show_lists(message):
    if message.chat.type not in ["group", "supergroup"]:
        return
    if not is_real_admin(message.chat.id, message.from_user.id):
        return

    data = sync_from_badges(message.chat.id)

    def format_platoon(uids):
        if not uids:
            return "— Пока никого нет\n"
        lines = []
        for idx, uid in enumerate(uids, 1):
            try:
                m = bot.get_chat_member(message.chat.id, uid)
                name = m.user.first_name
                if m.user.last_name:
                    name += f" {m.user.last_name}"
                lines.append(f"{idx}. <a href='tg://user?id={uid}'>{name}</a>")
            except Exception:
                lines.append(f"{idx}. Участник (ID: {uid})")
        return "\n".join(lines) + "\n"

    text = (
        f"📋 <b>Список личного состава</b>\n\n"
        f"🔹 <b>116 взвод ({len(data['116'])} чел.):</b>\n{format_platoon(data['116'])}\n"
        f"🔸 <b>117 взвод ({len(data['117'])} чел.):</b>\n{format_platoon(data['117'])}"
    )
    bot.send_message(
        message.chat.id,
        text,
        parse_mode="HTML",
        message_thread_id=message.message_thread_id
    )

@bot.message_handler(commands=["reset"])
def reset_user(message):
    if message.chat.type not in ["group", "supergroup"]:
        return
    if not is_real_admin(message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message:
        bot.reply_to(message, "Отправьте команду /reset ответом (Reply) на сообщение бойца, которому нужно сбросить взвод.")
        return

    target_id = message.reply_to_message.from_user.id
    target_name = message.reply_to_message.from_user.first_name
    data = sync_from_badges(message.chat.id)

    removed = False
    for p in ["116", "117"]:
        if target_id in data[p]:
            data[p].remove(target_id)
            removed = True

    if removed:
        save_data(data)
        if not is_real_admin(message.chat.id, target_id):
            remove_platoon_badge(message.chat.id, target_id)
        bot.reply_to(message, f"✅ Взвод и подпись для {target_name} сброшены. Теперь он может выбрать взвод заново.")
    else:
        bot.reply_to(message, f"Пользователь {target_name} ещё не выбирал взвод.")

@bot.message_handler(content_types=["new_chat_members"])
def greet_new_members(message):
    for new_user in message.new_chat_members:
        if new_user.is_bot:
            continue
        greet = bot.send_message(
            message.chat.id,
            f"👋 Добро пожаловать, <a href='tg://user?id={new_user.id}'>{new_user.first_name}</a>!\n"
            f"Нажмите кнопку своего взвода в закрепленном сообщении Общего чата (или вызовите /vzvody), чтобы открыть доступ к своей теме.",
            parse_mode="HTML",
            message_thread_id=message.message_thread_id
        )
        delete_later(message.chat.id, greet.message_id, 30.0)

@bot.callback_query_handler(func=lambda call: call.data in ["join_116", "join_117"])
def handle_join(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    chosen_platoon = "116" if call.data == "join_116" else "117"
    data = sync_from_badges(chat_id)

    current_platoon = None
    if user_id in data["116"]:
        current_platoon = "116"
    elif user_id in data["117"]:
        current_platoon = "117"

    if current_platoon is not None:
        if current_platoon == chosen_platoon:
            bot.answer_callback_query(call.id, f"Вы уже закреплены за {current_platoon} взводом.", show_alert=True)
        else:
            bot.answer_callback_query(call.id, f"⛔ Ошибка! Вы уже выбрали {current_platoon} взвод. Самостоятельно сменить взвод нельзя — обратитесь к администратору.", show_alert=True)
        return

    data[chosen_platoon].append(user_id)
    save_data(data)

    if not is_real_admin(chat_id, user_id):
        set_platoon_badge(chat_id, user_id, f"{chosen_platoon} взвод")

    bot.answer_callback_query(call.id, f"✅ Готово! Вы закреплены за {chosen_platoon} взводом. Смена взвода теперь недоступна.", show_alert=True)

@bot.message_handler(func=lambda m: True, content_types=[
    "text", "photo", "video", "document", "audio", "voice", "sticker", "animation", "video_note"
])
def handle_messages(message):
    if message.chat.type not in ["group", "supergroup"]:
        return

    chat_id = message.chat.id
    user_id = message.from_user.id
    thread_id = message.message_thread_id
    text_content = (message.text or message.caption or "").lower()

    if is_real_admin(chat_id, user_id) and ("@116" in text_content or "@117" in text_content):
        data = sync_from_badges(chat_id)
        for platoon_num in ["116", "117"]:
            if f"@{platoon_num}" in text_content and data[platoon_num]:
                mentions = " ".join([f"<a href='tg://user?id={uid}'>\u200b</a>" for uid in data[platoon_num]])
                bot.send_message(
                    chat_id,
                    f"📢 <b>Внимание, {platoon_num} взвод!</b>{mentions}",
                    parse_mode="HTML",
                    message_thread_id=thread_id
                )

    if thread_id not in [TOPIC_116, TOPIC_117]:
        return

    if is_real_admin(chat_id, user_id):
        return

    data = sync_from_badges(chat_id)
    allowed = (thread_id == TOPIC_116 and user_id in data["116"]) or (thread_id == TOPIC_117 and user_id in data["117"])

    if not allowed:
        try:
            bot.delete_message(chat_id, message.message_id)
            warn = bot.send_message(
                chat_id,
                f"⚠️ {message.from_user.first_name}, у вас нет доступа к этой теме. Перейдите в Общий чат и нажмите /vzvody.",
                message_thread_id=thread_id
            )
            delete_later(chat_id, warn.message_id, 10.0)
        except Exception:
            pass

threading.Thread(target=run_web, daemon=True).start()
print("Бот успешно запущен!")
bot.infinity_polling(skip_pending=True)
