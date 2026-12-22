import json, os, threading, uuid
from flask import Flask
import telebot
from telebot import types

TOKEN = "9112311455:AAHw5Kr8Qoo7OAGeA5Xvz9GNR3rCW9plMDk"
TOPIC_116, TOPIC_117 = 3, 2

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "platoons.json")
INFO_FILE = os.path.join(BASE_DIR, "info.txt")
POLLS_FILE = os.path.join(BASE_DIR, "polls.json")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

@app.route("/")
def index():
    return "Bot is running!"

def run_web():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

def is_admin(chat_id, uid):
    try:
        m = bot.get_chat_member(chat_id, uid)
        if m.status == "creator":
            return True
        if m.status == "administrator":
            return any([m.can_delete_messages, m.can_restrict_members, m.can_promote_members,
                        m.can_change_info, m.can_invite_users, m.can_pin_messages, m.can_manage_topics])
    except Exception:
        pass
    return False

def sync_badges(chat_id):
    data = load_json(DATA_FILE, {"116": [], "117": []})
    changed = False
    try:
        for m in bot.get_chat_administrators(chat_id):
            t = (m.custom_title or "").strip().lower()
            uid = m.user.id
            if t == "116 взвод" and uid not in data["116"]:
                data["116"].append(uid)
                changed = True
            elif t == "117 взвод" and uid not in data["117"]:
                data["117"].append(uid)
                changed = True
        if changed:
            save_json(DATA_FILE, data)
    except Exception:
        pass
    return data

def set_badge(chat_id, uid, title, active=True):
    try:
        bot.promote_chat_member(chat_id, uid, can_manage_chat=active)
        if active:
            bot.set_chat_administrator_custom_title(chat_id, uid, title)
    except Exception:
        pass

def del_later(chat_id, mid, delay=20.0):
    threading.Timer(delay, lambda: bot.delete_message(chat_id, mid) if mid else None).start()

def poll_text(p):
    y16, n16 = len(p["yes_116"]), len(p["no_116"])
    y17, n17 = len(p["yes_117"]), len(p["no_117"])
    return (f"📊 <b>Опрос:</b> {p['q']}\n\n"
            f"🔹 <b>116 взвод:</b> ✅ За — {y16} | ❌ Против — {n16}\n"
            f"🔸 <b>117 взвод:</b> ✅ За — {y17} | ❌ Против — {n17}\n\n"
            f"<i>Всего ответило: {y16 + n16 + y17 + n17} чел.</i>")

def poll_kb(pid):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ За", callback_data=f"poll_yes_{pid}"),
           types.InlineKeyboardButton("❌ Против", callback_data=f"poll_no_{pid}"))
    return kb

@bot.message_handler(commands=["start"], func=lambda m: m.chat.type == "private")
def priv_start(m):
    bot.send_message(m.chat.id, "👋 Привет! Теперь я могу присылать вам памятку группы в личку по команде /info.")

@bot.message_handler(commands=["vzvody"])
def cmd_vzvody(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    sync_badges(m.chat.id)
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("116 взвод", callback_data="join_116"),
           types.InlineKeyboardButton("117 взвод", callback_data="join_117"))
    bot.send_message(m.chat.id, "Выберите свой взвод", message_thread_id=m.message_thread_id, reply_markup=kb)

@bot.message_handler(commands=["spisok"])
def cmd_spisok(m):
    if m.chat.type not in ["group", "supergroup"] or not is_admin(m.chat.id, m.from_user.id):
        return
    data = sync_badges(m.chat.id)
    def fmt(uids):
        if not uids:
            return "— Пока никого нет\n"
        res = []
        for i, uid in enumerate(uids, 1):
            try:
                u = bot.get_chat_member(m.chat.id, uid).user
                name = f"{u.first_name} {u.last_name}".strip() if u.last_name else u.first_name
                res.append(f"{i}. <a href='tg://user?id={uid}'>{name}</a>")
            except Exception:
                res.append(f"{i}. ID: {uid}")
        return "\n".join(res) + "\n"
    txt = (f"📋 <b>Список личного состава</b>\n\n"
           f"🔹 <b>116 взвод ({len(data['116'])} чел.):</b>\n{fmt(data['116'])}\n"
           f"🔸 <b>117 взвод ({len(data['117'])} чел.):</b>\n{fmt(data['117'])}")
    bot.send_message(m.chat.id, txt, parse_mode="HTML", message_thread_id=m.message_thread_id)

@bot.message_handler(commands=["reset"])
def cmd_reset(m):
    if m.chat.type not in ["group", "supergroup"] or not is_admin(m.chat.id, m.from_user.id):
        return
    if not m.reply_to_message:
        bot.reply_to(m, "Ответьте (Reply) командой /reset на сообщение бойца.")
        return
    tid = m.reply_to_message.from_user.id
    tname = m.reply_to_message.from_user.first_name
    data = sync_badges(m.chat.id)
    if any(tid in data[p] for p in ["116", "117"]):
        for p in ["116", "117"]:
            if tid in data[p]:
                data[p].remove(tid)
        save_json(DATA_FILE, data)
        if not is_admin(m.chat.id, tid):
            set_badge(m.chat.id, tid, "", False)
        bot.reply_to(m, f"✅ Взвод для {tname} сброшен.")
    else:
        bot.reply_to(m, f"{tname} ещё не выбирал взвод.")

@bot.message_handler(commands=["opros"])
def cmd_opros(m):
    if m.chat.type not in ["group", "supergroup"] or not is_admin(m.chat.id, m.from_user.id):
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.reply_to(m, "Пример: /opros Кто едет на выезд в субботу?")
        return
    pid = uuid.uuid4().hex[:8]
    polls = load_json(POLLS_FILE, {})
    polls[pid] = {"q": parts[1].strip(), "yes_116": [], "no_116": [], "yes_117": [], "no_117": []}
    save_json(POLLS_FILE, polls)
    bot.send_message(m.chat.id, poll_text(polls[pid]), parse_mode="HTML",
                     message_thread_id=m.message_thread_id, reply_markup=poll_kb(pid))
    del_later(m.chat.id, m.message_id, 1.0)

@bot.message_handler(commands=["set_info"])
def cmd_set_info(m):
    if m.chat.type not in ["group", "supergroup"] or not is_admin(m.chat.id, m.from_user.id):
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.reply_to(m, "Напишите текст памятки после команды /set_info")
        return
    with open(INFO_FILE, "w", encoding="utf-8") as f:
        f.write(parts[1].strip())
    msg = bot.reply_to(m, "✅ Памятка сохранена! Вызов по команде /info.")
    del_later(m.chat.id, msg.message_id, 10.0)

@bot.message_handler(commands=["info"])
def cmd_info(m):
    txt = open(INFO_FILE, "r", encoding="utf-8").read().strip() if os.path.exists(INFO_FILE) else "ℹ️ Памятка пока пуста."
    if m.chat.type == "private":
        bot.send_message(m.chat.id, f"📌 <b>Памятка:</b>\n\n{txt}", parse_mode="HTML")
        return
    del_later(m.chat.id, m.message_id, 3.0)
    try:
        bot.send_message(m.from_user.id, f"📌 <b>Памятка:</b>\n\n{txt}", parse_mode="HTML")
        ok = bot.send_message(m.chat.id, f"📩 {m.from_user.first_name}, отправил памятку в личку.", message_thread_id=m.message_thread_id)
        del_later(m.chat.id, ok.message_id, 8.0)
    except Exception:
        uname = bot.get_me().username
        w = bot.send_message(m.chat.id, f"⚠️ {m.from_user.first_name}, сначала запустите меня в личке (@{uname}), затем повторите /info.", message_thread_id=m.message_thread_id)
        del_later(m.chat.id, w.message_id, 15.0)

@bot.message_handler(content_types=["new_chat_members"])
def on_join(m):
    for u in m.new_chat_members:
        if not u.is_bot:
            g = bot.send_message(m.chat.id, f"👋 Добро пожаловать, {u.first_name}! Выберите свой взвод в закрепленном сообщении или через /vzvody.", message_thread_id=m.message_thread_id)
            del_later(m.chat.id, g.message_id, 30.0)

@bot.callback_query_handler(func=lambda c: c.data.startswith("poll_"))
def cb_poll(c):
    _, vote, pid = c.data.split("_")
    polls = load_json(POLLS_FILE, {})
    if pid not in polls:
        bot.answer_callback_query(c.id, "Опрос устарел.", show_alert=True)
        return
    uid, cid = c.from_user.id, c.message.chat.id
    data = sync_badges(cid)
    pl = "116" if uid in data["116"] else ("117" if uid in data["117"] else None)
    if not pl:
        bot.answer_callback_query(c.id, "⚠️ Сначала выберите свой взвод (/vzvody)!", show_alert=True)
        return
    p = polls[pid]
    for k in [f"yes_{pl}", f"no_{pl}"]:
        if uid in p[k]:
            p[k].remove(uid)
    p[f"{vote}_{pl}"].append(uid)
    save_json(POLLS_FILE, polls)
    try:
        bot.edit_message_text(poll_text(p), cid, c.message.message_id, parse_mode="HTML", reply_markup=poll_kb(pid))
    except Exception:
        pass
    bot.answer_callback_query(c.id, "Голос учтён!")

@bot.callback_query_handler(func=lambda c: c.data in ["join_116", "join_117"])
def cb_join(c):
    uid, cid = c.from_user.id, c.message.chat.id
    ch = "116" if c.data == "join_116" else "117"
    data = sync_badges(cid)
    cur = "116" if uid in data["116"] else ("117" if uid in data["117"] else None)
    if cur:
        msg = f"Вы уже в {cur} взводе." if cur == ch else f"⛔ Вы уже выбрали {cur} взвод. Сменить нельзя."
        bot.answer_callback_query(c.id, msg, show_alert=True)
        return
    data[ch].append(uid)
    save_json(DATA_FILE, data)
    if not is_admin(cid, uid):
        set_badge(cid, uid, f"{ch} взвод", True)
    bot.answer_callback_query(c.id, f"✅ Вы записаны в {ch} взвод!", show_alert=True)

@bot.message_handler(func=lambda m: True, content_types=["text", "photo", "video", "document", "audio", "voice", "sticker", "animation", "video_note"])
def on_msg(m):
if m.chat.type not in ["group", "supergroup"]:
return
cid, uid, tid = m.chat.id, m.from_user.id, m.message_thread_id
txt = (m.text or m.caption or "").lower()
if is_admin(cid, uid) and ("@116" in txt or "@117" in txt):
data = sync_badges(cid)
for pl in ["116", "117"]:
if f"@{pl}" in txt and data[pl]:
tags = " ".join([f"\u200b" for u in data[pl]])
bot.send_message(cid, f"📢 Внимание, {pl} взвод!{tags}", parse_mode="HTML", message_thread_id=tid)
if tid in [TOPIC_116, TOPIC_117] and not is_admin(cid, uid):
data = sync_badges(cid)
if not ((tid == TOPIC_116 and uid in data["116"]) or (tid == TOPIC_117 and uid in data["117"])):
try:
bot.delete_message(cid, m.message_id)
w = bot.send_message(cid, f"⚠️ {m.from_user.first_name}, нет доступа к этой теме. Выберите взвод в Общем чате (/vzvody).", message_thread_id=tid)
del_later(cid, w.message_id, 10.0)
except Exception:
pass
threading.Thread(target=run_web, daemon=True).start()
print("Бот успешно запущен!")
bot.infinity_polling(skip_pending=True)
