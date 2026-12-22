import json, os, threading, uuid
from flask import Flask
import telebot
from telebot import types

TOKEN = "9112311455:AAHw5Kr8Qoo7OAGeA5Xvz9GNR3rCW9plMDk"
TOPIC_116, TOPIC_117 = 3, 2

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_F = os.path.join(BASE, "platoons.json")
DOCS_F = os.path.join(BASE, "docs.json")
POLL_F = os.path.join(BASE, "polls.json")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

@app.route("/")
def index():
    return "OK"

def run_web():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

def r_json(p, d):
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return d

def w_json(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)

def is_adm(cid, uid):
    try:
        m = bot.get_chat_member(cid, uid)
        if m.status == "creator":
            return True
        if m.status == "administrator":
            return any([m.can_delete_messages, m.can_restrict_members, m.can_promote_members,
                        m.can_change_info, m.can_invite_users, m.can_pin_messages, m.can_manage_topics])
    except Exception:
        pass
    return False

def sync_db(cid):
    d = r_json(DATA_F, {"116": [], "117": []})
    ch = False
    try:
        for m in bot.get_chat_administrators(cid):
            t = (m.custom_title or "").strip().lower()
            u = m.user.id
            if t == "116 взвод" and u not in d["116"]:
                d["116"].append(u)
                ch = True
            elif t == "117 взвод" and u not in d["117"]:
                d["117"].append(u)
                ch = True
        if ch:
            w_json(DATA_F, d)
    except Exception:
        pass
    return d

def set_tag(cid, uid, title, on=True):
    try:
        bot.promote_chat_member(cid, uid, can_manage_chat=on)
        if on:
            bot.set_chat_administrator_custom_title(cid, uid, title)
    except Exception:
        pass

def del_msg(cid, mid, sec=1.0):
    def _d():
        try:
            if mid:
                bot.delete_message(cid, mid)
        except Exception:
            pass
    threading.Timer(sec, _d).start()
def u_link(uid, name):
    return chr(60) + f"a href='tg://user?id={uid}'" + chr(62) + name + chr(60) + "/a" + chr(62)

DOC_TITLES = {"plan": "📅 Планы на неделю", "rasp": "🕒 Расписание", "info": "📌 Памятка"}

def send_doc_pm(uid, key):
    docs = r_json(DOCS_F, {})
    title = DOC_TITLES.get(key, "Информация")
    if key not in docs:
        bot.send_message(uid, f"ℹ️ Раздел «{title}» пока не заполнен администратором.")
        return
    item = docs[key]
    if item["type"] == "photo":
        cap = f"<b>{title}</b>\n\n{item['text']}" if item.get("text") else f"<b>{title}</b>"
        bot.send_photo(uid, item["file_id"], caption=cap, parse_mode="HTML")
    else:
        bot.send_message(uid, f"<b>{title}</b>\n\n{item['text']}", parse_mode="HTML")

def p_txt(p):
    y1, n1 = len(p["yes_116"]), len(p["no_116"])
    y2, n2 = len(p["yes_117"]), len(p["no_117"])
    return (f"📊 <b>Опрос:</b> {p['q']}\n\n"
            f"🔹 <b>116 взвод:</b> ✅ За — {y1} | ❌ Против — {n1}\n"
            f"🔸 <b>117 взвод:</b> ✅ За — {y2} | ❌ Против — {n2}\n\n"
            f"<i>Всего ответило: {y1 + n1 + y2 + n2} чел.</i>")

def p_kb(pid):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ За", callback_data=f"poll_yes_{pid}"),
           types.InlineKeyboardButton("❌ Против", callback_data=f"poll_no_{pid}"))
    return kb

@bot.message_handler(commands=["start"], func=lambda m: m.chat.type == "private")
def priv_start(m):
    pts = m.text.split(maxsplit=1)
    if len(pts) > 1 and pts[1] in DOC_TITLES:
        send_doc_pm(m.chat.id, pts[1])
        return
    bot.send_message(m.chat.id, "👋 Привет! Используйте кнопки в закрепленных сообщениях группы, чтобы получить планы, расписание или памятку.")

@bot.message_handler(commands=["vzvody"])
def cmd_vzvody(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    sync_db(m.chat.id)
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("116 взвод", callback_data="join_116"),
           types.InlineKeyboardButton("117 взвод", callback_data="join_117"))
    bot.send_message(m.chat.id, "Выберите свой взвод", message_thread_id=m.message_thread_id, reply_markup=kb)

@bot.message_handler(commands=["menu"])
def cmd_menu(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("📅 Планы на неделю", callback_data="doc_plan"))
    kb.add(types.InlineKeyboardButton("🕒 Расписание", callback_data="doc_rasp"),
           types.InlineKeyboardButton("📌 Памятка", callback_data="doc_info"))
    bot.send_message(m.chat.id, "📂 <b>Информационный раздел</b>\nНажмите кнопку, чтобы получить данные в личные сообщения:", parse_mode="HTML", message_thread_id=m.message_thread_id, reply_markup=kb)

@bot.message_handler(commands=["spisok"])
def cmd_spisok(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    if not is_adm(m.chat.id, m.from_user.id):
        return
    d = sync_db(m.chat.id)
    def fmt(uids):
        if not uids:
            return "— Пока никого нет\n"
        out = []
        for i, uid in enumerate(uids, 1):
            try:
                u = bot.get_chat_member(m.chat.id, uid).user
                nm = f"{u.first_name} {u.last_name}".strip() if u.last_name else u.first_name
                out.append(f"{i}. {u_link(uid, nm)}")
            except Exception:
                out.append(f"{i}. ID: {uid}")
        return "\n".join(out) + "\n"
    txt = (f"📋 <b>Список личного состава</b>\n\n"
           f"🔹 <b>116 взвод ({len(d['116'])} чел.):</b>\n{fmt(d['116'])}\n"
           f"🔸 <b>117 взвод ({len(d['117'])} чел.):</b>\n{fmt(d['117'])}")
    bot.send_message(m.chat.id, txt, parse_mode="HTML", message_thread_id=m.message_thread_id)
@bot.message_handler(commands=["reset"])
def cmd_reset(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    if not is_adm(m.chat.id, m.from_user.id):
        return
    if not m.reply_to_message:
        r = bot.send_message(m.chat.id, "Ответьте (Reply) командой /reset на сообщение бойца.", message_thread_id=m.message_thread_id)
        del_msg(m.chat.id, r.message_id, 8.0)
        return
    tid = m.reply_to_message.from_user.id
    tnm = m.reply_to_message.from_user.first_name
    d = sync_db(m.chat.id)
    if any(tid in d[p] for p in ["116", "117"]):
        for p in ["116", "117"]:
            if tid in d[p]:
                d[p].remove(tid)
        w_json(DATA_F, d)
        if not is_adm(m.chat.id, tid):
            set_tag(m.chat.id, tid, "", False)
        r = bot.send_message(m.chat.id, f"✅ Взвод для {tnm} сброшен.", message_thread_id=m.message_thread_id)
        del_msg(m.chat.id, r.message_id, 10.0)
    else:
        r = bot.send_message(m.chat.id, f"{tnm} ещё не выбирал взвод.", message_thread_id=m.message_thread_id)
        del_msg(m.chat.id, r.message_id, 8.0)

@bot.message_handler(commands=["opros"])
def cmd_opros(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    if not is_adm(m.chat.id, m.from_user.id):
        return
    pts = m.text.split(maxsplit=1)
    if len(pts) < 2 or not pts[1].strip():
        r = bot.send_message(m.chat.id, "Пример: /opros Кто едет на выезд в субботу?", message_thread_id=m.message_thread_id)
        del_msg(m.chat.id, r.message_id, 8.0)
        return
    pid = uuid.uuid4().hex[:8]
    ps = r_json(POLL_F, {})
    ps[pid] = {"q": pts[1].strip(), "yes_116": [], "no_116": [], "yes_117": [], "no_117": []}
    w_json(POLL_F, ps)
    bot.send_message(m.chat.id, p_txt(ps[pid]), parse_mode="HTML", message_thread_id=m.message_thread_id, reply_markup=p_kb(pid))

def save_doc_handler(m, key):
    if m.chat.type not in ["group", "supergroup"]:
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    if not is_adm(m.chat.id, m.from_user.id):
        return
    raw = m.caption if m.photo else m.text
    pts = (raw or "").split(maxsplit=1)
    txt = pts[1].strip() if len(pts) > 1 else ""
    if not m.photo and not txt:
        r = bot.send_message(m.chat.id, f"Отправьте текст или фото с подписью /set_{key}", message_thread_id=m.message_thread_id)
        del_msg(m.chat.id, r.message_id, 8.0)
        return
    docs = r_json(DOCS_F, {})
    if m.photo:
        docs[key] = {"type": "photo", "file_id": m.photo[-1].file_id, "text": txt}
    else:
        docs[key] = {"type": "text", "text": txt}
    w_json(DOCS_F, docs)
    msg = bot.send_message(m.chat.id, f"✅ Раздел «{DOC_TITLES[key]}» обновлён!", message_thread_id=m.message_thread_id)
    del_msg(m.chat.id, msg.message_id, 6.0)

@bot.message_handler(commands=["set_plan"], content_types=["text", "photo"])
def cmd_set_plan(m):
    save_doc_handler(m, "plan")

@bot.message_handler(commands=["set_rasp"], content_types=["text", "photo"])
def cmd_set_rasp(m):
    save_doc_handler(m, "rasp")

@bot.message_handler(commands=["set_info"], content_types=["text", "photo"])
def cmd_set_info(m):
    save_doc_handler(m, "info")

@bot.message_handler(commands=["plan", "rasp", "info"])
def cmd_get_doc(m):
    key = m.text.split()[0].lstrip("/").split("@")[0]
    if m.chat.type == "private":
        send_doc_pm(m.chat.id, key)
        return
    del_msg(m.chat.id, m.message_id, 1.0)
    try:
        send_doc_pm(m.from_user.id, key)
    except Exception:
        pass

@bot.message_handler(content_types=["new_chat_members"])
def on_join(m):
    for u in m.new_chat_members:
        if not u.is_bot:
            g = bot.send_message(m.chat.id, f"👋 Добро пожаловать, {u.first_name}! Выберите свой взвод в закрепленном сообщении или через /vzvody.", message_thread_id=m.message_thread_id)
            del_msg(m.chat.id, g.message_id, 30.0)

@bot.callback_query_handler(func=lambda c: c.data.startswith("doc_"))
def cb_doc(c):
    key = c.data.split("_")[1]
    try:
        send_doc_pm(c.from_user.id, key)
        bot.answer_callback_query(c.id, f"📩 Раздел «{DOC_TITLES[key]}» отправлен вам в личные сообщения!")
    except Exception:
        un = bot.get_me().username
        bot.answer_callback_query(c.id, url=f"https://t.me{un}?start={key}")

@bot.callback_query_handler(func=lambda c: c.data.startswith("poll_"))
def cb_poll(c):
    _, vote, pid = c.data.split("_")
    ps = r_json(POLL_F, {})
    if pid not in ps:
        bot.answer_callback_query(c.id, "Опрос устарел.", show_alert=True)
        return
    uid, cid = c.from_user.id, c.message.chat.id
    d = sync_db(cid)
    pl = "116" if uid in d["116"] else ("117" if uid in d["117"] else None)
    if not pl:
        bot.answer_callback_query(c.id, "⚠️ Сначала выберите свой взвод (/vzvody)!", show_alert=True)
        return
    p = ps[pid]
    for k in [f"yes_{pl}", f"no_{pl}"]:
        if uid in p[k]:
            p[k].remove(uid)
    p[f"{vote}_{pl}"].append(uid)
    w_json(POLL_F, ps)
    try:
        bot.edit_message_text(p_txt(p), cid, c.message.message_id, parse_mode="HTML", reply_markup=p_kb(pid))
    except Exception:
        pass
    bot.answer_callback_query(c.id, "Голос учтён!")

@bot.callback_query_handler(func=lambda c: c.data in ["join_116", "join_117"])
def cb_join(c):
    uid, cid = c.from_user.id, c.message.chat.id
    ch = "116" if c.data == "join_116" else "117"
    d = sync_db(cid)
    cur = "116" if uid in d["116"] else ("117" if uid in d["117"] else None)
    if cur:
        msg = f"Вы уже в {cur} взводе." if cur == ch else f"⛔ Вы уже выбрали {cur} взвод. Сменить нельзя."
        bot.answer_callback_query(c.id, msg, show_alert=True)
        return
    d[ch].append(uid)
    w_json(DATA_F, d)
    if not is_adm(cid, uid):
        set_tag(cid, uid, f"{ch} взвод", True)
    bot.answer_callback_query(c.id, f"✅ Вы записаны в {ch} взвод!", show_alert=True)

@bot.message_handler(func=lambda m: True, content_types=["text", "photo", "video", "document", "audio", "voice", "sticker", "animation", "video_note"])
def on_msg(m):
    if m.chat.type not in ["group", "supergroup"]:
        return
    cid, uid, tid = m.chat.id, m.from_user.id, m.message_thread_id
    txt = (m.text or m.caption or "").lower()
    if txt.startswith("/"):
        del_msg(cid, m.message_id, 1.0)
        return
    if is_adm(cid, uid) and ("@116" in txt or "@117" in txt):
        d = sync_db(cid)
        for pl in ["116", "117"]:
            if f"@{pl}" in txt and d[pl]:
                tags = " ".join([u_link(u, "\u200b") for u in d[pl]])
                bot.send_message(cid, f"📢 <b>Внимание, {pl} взвод!</b>{tags}", parse_mode="HTML", message_thread_id=tid)
    if tid in [TOPIC_116, TOPIC_117] and not is_adm(cid, uid):
        data = sync_db(cid)
        if not ((tid == TOPIC_116 and uid in data["116"]) or (tid == TOPIC_117 and uid in data["117"])):
            try:
                bot.delete_message(cid, m.message_id)
                w = bot.send_message(cid, f"⚠️ {m.from_user.first_name}, нет доступа к этой теме. Выберите взвод в Общем чате (/vzvody).", message_thread_id=tid)
                del_msg(cid, w.message_id, 10.0)
            except Exception:
                pass

threading.Thread(target=run_web, daemon=True).start()
print("Бот успешно запущен!")
bot.infinity_polling(skip_pending=True)
