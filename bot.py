import asyncio
import json
import os
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder

TOKEN = os.getenv("BOT_TOKEN", "8735012744:AAHL0nmD_0qXsdR1twVrjKujcXGrJMSAmyU")
DB_FILE = "zumar_db.json"

MONTHS = ["Yanvar","Fevral","Mart","Aprel","May","Iyun",
          "Iyul","Avgust","Sentabr","Oktabr","Noyabr","Dekabr"]

DEFAULT_TASKS = [
    {"id":"t1","time":"8:00","name":"Do'konni vaqtida ochish","smena":1,"amount":15000,"type":"plus"},
    {"id":"t2","time":"8:10","name":"Mashina va doskani chiqarish","smena":1,"amount":10000,"type":"plus"},
    {"id":"t3","time":"8:30","name":"Tozalik","smena":1,"amount":25000,"type":"plus"},
    {"id":"t4","time":"1","name":"Polni artish","smena":1,"amount":5000,"type":"plus"},
    {"id":"t5","time":"2","name":"Tashqarini to'liq supurish","smena":1,"amount":5000,"type":"minus"},
    {"id":"t6","time":"3","name":"Ichkari xonani tozalash ½","smena":1,"amount":5000,"type":"plus"},
    {"id":"t7","time":"4","name":"Kassani oldini artish","smena":1,"amount":5000,"type":"plus"},
    {"id":"t8","time":"Ish davomida","name":"Chek aparatining nazorati","smena":1,"amount":10000,"type":"plus"},
    {"id":"t9","time":"10:30","name":"2 ta bo'limni artish","smena":1,"amount":15000,"type":"minus"},
    {"id":"t10","time":"12:00","name":"Kitoblarni vetrinaga to'ldirish","smena":1,"amount":15000,"type":"plus"},
    {"id":"t11","time":"13:00","name":"Har kuni 5ta kitobni o'rganib chiqish","smena":1,"amount":10000,"type":"minus"},
    {"id":"t12","time":"15:00","name":"Axlatlarni to'kish","smena":1,"amount":10000,"type":"plus"},
    {"id":"t13","time":"16:00","name":"Ishni(kassani) topshirish","smena":1,"amount":10000,"type":"plus"},
    {"id":"t14","time":"16:00","name":"Do'konga vaqtida kelish","smena":2,"amount":10000,"type":"plus"},
    {"id":"t15","time":"16:30","name":"Tozalik","smena":2,"amount":25000,"type":"plus"},
    {"id":"t16","time":"1","name":"Polni artish","smena":2,"amount":5000,"type":"plus"},
    {"id":"t17","time":"2","name":"Ichkari xonani tozalash ½","smena":2,"amount":5000,"type":"plus"},
    {"id":"t18","time":"3","name":"Tashqarini supurish","smena":2,"amount":5000,"type":"plus"},
    {"id":"t19","time":"4","name":"Kassani oldini artish","smena":2,"amount":5000,"type":"plus"},
    {"id":"t20","time":"Ish davomida","name":"Chek aparati nazorati","smena":2,"amount":5000,"type":"plus"},
    {"id":"t21","time":"17:30","name":"2 ta bo'limni artish","smena":2,"amount":10000,"type":"minus"},
    {"id":"t22","time":"19:00","name":"Har kuni 5ta kitobni o'rganib chiqish","smena":2,"amount":10000,"type":"plus"},
    {"id":"t23","time":"20:30","name":"Kitoblarni vetrinaga to'ldirish","smena":2,"amount":10000,"type":"plus"},
    {"id":"t24","time":"21:00","name":"Gazonga(gullarga) suv ochish","smena":2,"amount":5000,"type":"plus"},
    {"id":"t25","time":"21:30","name":"Mashina va doskani kiritish","smena":2,"amount":5000,"type":"plus"},
    {"id":"t26","time":"22:00","name":"Do'konni yopish","smena":2,"amount":10000,"type":"plus"},
]

# ══════════════════════════════════════════
# DATABASE
# ══════════════════════════════════════════

def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "users": [{"id": "admin", "name": "Administrator", "login": "admin",
                   "pass": "admin123", "role": "admin", "active": True, "telegram_id": None}],
        "tasks": DEFAULT_TASKS,
        "journal": {}
    }

def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

def get_user_by_tid(tid):
    db = load_db()
    return next((u for u in db["users"] if u.get("telegram_id") == tid and u.get("active", True)), None)

def fmt_money(n):
    return f"{int(n or 0):,}".replace(",", " ")

def today_str():
    return datetime.now().strftime("%Y-%m-%d")

def fmt_date(s):
    y, m, d = s.split("-")
    return f"{int(d)} {MONTHS[int(m)-1]} {y}"

def calc_earn(entry, smena, tasks):
    if not entry:
        return 0
    total = 0
    for t in tasks:
        if t["smena"] != smena:
            continue
        if not t.get("amount"):
            continue
        done = entry.get("tasks", {}).get(t["id"]) is True
        if t["type"] == "plus" and done:
            total += t["amount"]
        elif t["type"] == "minus" and not done:
            total -= t["amount"]
    return max(0, total)

def calc_month_earn(worker_id, month, year, db):
    prefix = f"{year}-{str(month).zfill(2)}"
    total = 0
    for date, day in db["journal"].items():
        if not date.startswith(prefix):
            continue
        for s in [1, 2]:
            entry = day.get(f"s{s}")
            if entry and entry.get("workerId") == worker_id:
                total += calc_earn(entry, s, db["tasks"])
    return total

# ══════════════════════════════════════════
# FSM STATES
# ══════════════════════════════════════════

class LoginState(StatesGroup):
    waiting_login = State()
    waiting_pass = State()

class AddWorkerState(StatesGroup):
    name = State()
    login = State()
    password = State()

class SmenaState(StatesGroup):
    choosing_smena = State()
    marking_tasks = State()

# ══════════════════════════════════════════
# KEYBOARDS
# ══════════════════════════════════════════

def admin_kb():
    kb = ReplyKeyboardBuilder()
    kb.button(text="👥 Xodimlar")
    kb.button(text="📋 Bugungi jurnal")
    kb.button(text="📊 Oylik hisobot")
    kb.button(text="⚙️ Vazifalar")
    kb.button(text="➕ Xodim qo'shish")
    kb.button(text="🚪 Chiqish")
    kb.adjust(2)
    return kb.as_markup(resize_keyboard=True)

def worker_kb():
    kb = ReplyKeyboardBuilder()
    kb.button(text="✅ Smena boshlash")
    kb.button(text="📊 Mening hisobim")
    kb.button(text="📅 Oylik daromad")
    kb.button(text="🚪 Chiqish")
    kb.adjust(2)
    return kb.as_markup(resize_keyboard=True)

def smena_kb():
    kb = ReplyKeyboardBuilder()
    kb.button(text="☀️ I-Smena (08:00-16:00)")
    kb.button(text="🌙 II-Smena (16:00-22:00)")
    kb.button(text="⬅️ Orqaga")
    kb.adjust(1)
    return kb.as_markup(resize_keyboard=True)

def tasks_inline_kb(tasks, smena, done_ids, entry_key):
    kb = InlineKeyboardBuilder()
    for t in tasks:
        if t["smena"] != smena:
            continue
        done = t["id"] in done_ids
        icon = "✅" if done else ("❌" if t["type"] == "minus" else "⬜")
        amt = f"+{fmt_money(t['amount'])}" if t["type"] == "plus" else f"-{fmt_money(t['amount'])}"
        label = f"{icon} {t['name']} ({amt} so'm)" if t["amount"] > 0 else f"{icon} {t['name']}"
        kb.button(text=label, callback_data=f"task:{entry_key}:{t['id']}")
    kb.button(text="💾 Saqlash", callback_data=f"save:{entry_key}")
    kb.adjust(1)
    return kb.as_markup()

# ══════════════════════════════════════════
# BOT INIT
# ══════════════════════════════════════════

bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# temp task states per user: {telegram_id: {date, smena, done_ids}}
temp_tasks = {}

# ══════════════════════════════════════════
# HANDLERS
# ══════════════════════════════════════════

@dp.message(Command("start"))
async def cmd_start(msg: types.Message, state: FSMContext):
    user = get_user_by_tid(msg.from_user.id)
    if user:
        await msg.answer(
            f"👋 Xush kelibsiz, <b>{user['name']}</b>!\n💎 <b>Zumar</b> kitob do'koni tizimi",
            parse_mode="HTML",
            reply_markup=admin_kb() if user["role"] == "admin" else worker_kb()
        )
        return
    await state.set_state(LoginState.waiting_login)
    await msg.answer(
        "💎 <b>Zumar Kitob Do'koni</b>\n\n"
        "Tizimga kirish uchun loginингizни kiriting:",
        parse_mode="HTML",
        reply_markup=types.ReplyKeyboardRemove()
    )

@dp.message(LoginState.waiting_login)
async def process_login(msg: types.Message, state: FSMContext):
    await state.update_data(login=msg.text.strip())
    await state.set_state(LoginState.waiting_pass)
    await msg.answer("🔑 Parolingizni kiriting:")

@dp.message(LoginState.waiting_pass)
async def process_pass(msg: types.Message, state: FSMContext):
    data = await state.get_data()
    login = data.get("login")
    password = msg.text.strip()
    db = load_db()
    user = next((u for u in db["users"]
                 if u["login"] == login and u["pass"] == password and u.get("active", True)), None)
    if not user:
        await state.set_state(LoginState.waiting_login)
        await msg.answer("❌ Login yoki parol noto'g'ri. Qaytadan loginni kiriting:")
        return
    # Save telegram_id
    user["telegram_id"] = msg.from_user.id
    save_db(db)
    await state.clear()
    kb = admin_kb() if user["role"] == "admin" else worker_kb()
    await msg.answer(
        f"✅ Xush kelibsiz, <b>{user['name']}</b>!\n"
        f"{'👑 Super Admin' if user['role'] == 'admin' else '👤 Sotuvchi'}",
        parse_mode="HTML",
        reply_markup=kb
    )

@dp.message(F.text == "🚪 Chiqish")
async def logout(msg: types.Message, state: FSMContext):
    db = load_db()
    for u in db["users"]:
        if u.get("telegram_id") == msg.from_user.id:
            u["telegram_id"] = None
    save_db(db)
    await state.clear()
    await msg.answer("👋 Chiqildi. Qayta kirish uchun /start", reply_markup=types.ReplyKeyboardRemove())

# ══════════════════════════════════════════
# ADMIN HANDLERS
# ══════════════════════════════════════════

@dp.message(F.text == "👥 Xodimlar")
async def show_workers(msg: types.Message):
    user = get_user_by_tid(msg.from_user.id)
    if not user or user["role"] != "admin":
        return
    db = load_db()
    workers = [u for u in db["users"] if u["role"] != "admin"]
    if not workers:
        await msg.answer("👥 Xodimlar yo'q.", reply_markup=admin_kb())
        return
    now = datetime.now()
    text = "👥 <b>Xodimlar ro'yxati:</b>\n\n"
    for w in workers:
        earn = calc_month_earn(w["id"], now.month, now.year, db)
        status = "🟢" if w.get("active", True) else "🔴"
        text += f"{status} <b>{w['name']}</b>\n"
        text += f"   Login: <code>{w['login']}</code>\n"
        text += f"   Bu oy: <b>{fmt_money(earn)} so'm</b>\n\n"
    await msg.answer(text, parse_mode="HTML", reply_markup=admin_kb())

@dp.message(F.text == "📋 Bugungi jurnal")
async def today_journal(msg: types.Message):
    user = get_user_by_tid(msg.from_user.id)
    if not user or user["role"] != "admin":
        return
    db = load_db()
    today = today_str()
    text = f"📋 <b>Bugungi jurnal</b> — {fmt_date(today)}\n\n"
    found = False
    for s in [1, 2]:
        entry = db["journal"].get(today, {}).get(f"s{s}")
        if entry:
            found = True
            worker = next((u for u in db["users"] if u["id"] == entry.get("workerId")), None)
            earn = calc_earn(entry, s, db["tasks"])
            text += f"{'☀️' if s==1 else '🌙'} <b>{s}-Smena</b>\n"
            text += f"👤 {worker['name'] if worker else 'Noma\'lum'}\n"
            text += f"💰 <b>{fmt_money(earn)} so'm</b>\n"
            # task breakdown
            done_count = sum(1 for v in entry.get("tasks", {}).values() if v is True)
            total_tasks = len([t for t in db["tasks"] if t["smena"] == s])
            text += f"✅ {done_count}/{total_tasks} vazifa bajarildi\n\n"
    if not found:
        text += "⚠️ Bugun hali jurnal to'ldirilmagan."
    await msg.answer(text, parse_mode="HTML", reply_markup=admin_kb())

@dp.message(F.text == "📊 Oylik hisobot")
async def monthly_report(msg: types.Message):
    user = get_user_by_tid(msg.from_user.id)
    if not user:
        return
    db = load_db()
    now = datetime.now()

    if user["role"] == "admin":
        workers = [u for u in db["users"] if u["role"] != "admin"]
        text = f"📊 <b>{MONTHS[now.month-1]} {now.year} — Oylik hisobot</b>\n\n"
        for w in workers:
            earn = calc_month_earn(w["id"], now.month, now.year, db)
            text += f"👤 <b>{w['name']}</b>: {fmt_money(earn)} so'm\n"
        kb = admin_kb()
    else:
        earn = calc_month_earn(user["id"], now.month, now.year, db)
        prefix = f"{now.year}-{str(now.month).zfill(2)}"
        text = f"📊 <b>{MONTHS[now.month-1]} {now.year} — Mening hisobim</b>\n\n"
        days = []
        for date, day in db["journal"].items():
            if not date.startswith(prefix):
                continue
            for s in [1, 2]:
                e = day.get(f"s{s}")
                if e and e.get("workerId") == user["id"]:
                    days.append((date, s, calc_earn(e, s, db["tasks"])))
        days.sort(key=lambda x: x[0])
        for date, s, e in days:
            text += f"📅 {fmt_date(date)} — {s}-smena: <b>{fmt_money(e)} so'm</b>\n"
        text += f"\n💰 <b>Jami: {fmt_money(earn)} so'm</b>"
        kb = worker_kb()
    await msg.answer(text, parse_mode="HTML", reply_markup=kb)

@dp.message(F.text == "⚙️ Vazifalar")
async def show_tasks(msg: types.Message):
    user = get_user_by_tid(msg.from_user.id)
    if not user or user["role"] != "admin":
        return
    db = load_db()
    text = "⚙️ <b>Vazifalar ro'yxati</b>\n\n"
    for s in [1, 2]:
        text += f"{'☀️' if s==1 else '🌙'} <b>{s}-Smena:</b>\n"
        tasks = [t for t in db["tasks"] if t["smena"] == s]
        for t in tasks:
            sign = "➕" if t["type"] == "plus" else "➖"
            amt = f"{fmt_money(t['amount'])} so'm" if t["amount"] > 0 else "—"
            text += f"  {sign} [{t['time']}] {t['name']} — {amt}\n"
        text += "\n"
    await msg.answer(text, parse_mode="HTML", reply_markup=admin_kb())

@dp.message(F.text == "➕ Xodim qo'shish")
async def add_worker_start(msg: types.Message, state: FSMContext):
    user = get_user_by_tid(msg.from_user.id)
    if not user or user["role"] != "admin":
        return
    await state.set_state(AddWorkerState.name)
    await msg.answer("👤 Yangi xodim ismini kiriting:", reply_markup=types.ReplyKeyboardRemove())

@dp.message(AddWorkerState.name)
async def add_worker_name(msg: types.Message, state: FSMContext):
    await state.update_data(name=msg.text.strip())
    await state.set_state(AddWorkerState.login)
    await msg.answer("🔤 Login kiriting (masalan: sarvar):")

@dp.message(AddWorkerState.login)
async def add_worker_login(msg: types.Message, state: FSMContext):
    db = load_db()
    login = msg.text.strip().lower()
    if any(u["login"] == login for u in db["users"]):
        await msg.answer("❌ Bu login band! Boshqa login kiriting:")
        return
    await state.update_data(login=login)
    await state.set_state(AddWorkerState.password)
    await msg.answer("🔑 Parol kiriting:")

@dp.message(AddWorkerState.password)
async def add_worker_pass(msg: types.Message, state: FSMContext):
    data = await state.get_data()
    db = load_db()
    import time
    new_worker = {
        "id": f"w_{int(time.time())}",
        "name": data["name"],
        "login": data["login"],
        "pass": msg.text.strip(),
        "role": "worker",
        "active": True,
        "telegram_id": None
    }
    db["users"].append(new_worker)
    save_db(db)
    await state.clear()
    await msg.answer(
        f"✅ <b>{data['name']}</b> qo'shildi!\n"
        f"Login: <code>{data['login']}</code>\n"
        f"Parol: <code>{msg.text.strip()}</code>",
        parse_mode="HTML",
        reply_markup=admin_kb()
    )

# ══════════════════════════════════════════
# WORKER HANDLERS
# ══════════════════════════════════════════

@dp.message(F.text == "✅ Smena boshlash")
async def start_smena(msg: types.Message, state: FSMContext):
    user = get_user_by_tid(msg.from_user.id)
    if not user or user["role"] == "admin":
        return
    await state.set_state(SmenaState.choosing_smena)
    await msg.answer("Qaysi smena?", reply_markup=smena_kb())

@dp.message(F.text == "📊 Mening hisobim")
async def my_today(msg: types.Message):
    user = get_user_by_tid(msg.from_user.id)
    if not user or user["role"] == "admin":
        return
    db = load_db()
    today = today_str()
    text = f"📊 <b>Bugungi hisobim</b> — {fmt_date(today)}\n\n"
    found = False
    for s in [1, 2]:
        entry = db["journal"].get(today, {}).get(f"s{s}")
        if entry and entry.get("workerId") == user["id"]:
            found = True
            earn = calc_earn(entry, s, db["tasks"])
            done_count = sum(1 for v in entry.get("tasks", {}).values() if v is True)
            total = len([t for t in db["tasks"] if t["smena"] == s])
            text += f"{'☀️' if s==1 else '🌙'} <b>{s}-Smena:</b> {fmt_money(earn)} so'm\n"
            text += f"   ✅ {done_count}/{total} vazifa\n\n"
    if not found:
        text += "Bugun hali smena saqlanmagan."
    await msg.answer(text, parse_mode="HTML", reply_markup=worker_kb())

@dp.message(F.text == "📅 Oylik daromad")
async def worker_monthly(msg: types.Message):
    await monthly_report(msg)

@dp.message(SmenaState.choosing_smena, F.text.in_(["☀️ I-Smena (08:00-16:00)", "🌙 II-Smena (16:00-22:00)"]))
async def smena_chosen(msg: types.Message, state: FSMContext):
    user = get_user_by_tid(msg.from_user.id)
    if not user:
        return
    smena = 1 if "I-Smena" in msg.text else 2
    await state.clear()

    db = load_db()
    today = today_str()
    entry = db["journal"].get(today, {}).get(f"s{smena}")
    done_ids = set()
    if entry and entry.get("workerId") == user["id"]:
        done_ids = {k for k, v in entry.get("tasks", {}).items() if v is True}

    # Save temp state
    temp_tasks[msg.from_user.id] = {
        "date": today, "smena": smena, "done_ids": done_ids, "worker_id": user["id"]
    }

    tasks = [t for t in db["tasks"] if t["smena"] == smena]
    earn = calc_earn({"tasks": {tid: True for tid in done_ids}}, smena, db["tasks"])
    entry_key = f"{msg.from_user.id}"

    text = (f"{'☀️' if smena==1 else '🌙'} <b>{smena}-Smena</b> — {fmt_date(today)}\n"
            f"💰 Hisoblangan: <b>{fmt_money(earn)} so'm</b>\n\n"
            f"Bajargan vazifalaringizni belgilang:")

    await msg.answer(
        text,
        parse_mode="HTML",
        reply_markup=tasks_inline_kb(tasks, smena, done_ids, entry_key)
    )
    await msg.answer("⬆️ Yuqoridagi tugmalarni bosing:", reply_markup=worker_kb())

@dp.message(SmenaState.choosing_smena, F.text == "⬅️ Orqaga")
async def smena_back(msg: types.Message, state: FSMContext):
    await state.clear()
    await msg.answer("Bosh menyu:", reply_markup=worker_kb())

@dp.callback_query(F.data.startswith("task:"))
async def toggle_task(cb: types.CallbackQuery):
    _, entry_key, task_id = cb.data.split(":", 2)
    uid = cb.from_user.id
    if uid not in temp_tasks:
        await cb.answer("Sessiya tugagan. Qaytadan boshlang.", show_alert=True)
        return

    temp = temp_tasks[uid]
    if task_id in temp["done_ids"]:
        temp["done_ids"].discard(task_id)
    else:
        temp["done_ids"].add(task_id)

    db = load_db()
    smena = temp["smena"]
    tasks = [t for t in db["tasks"] if t["smena"] == smena]
    earn = calc_earn({"tasks": {tid: True for tid in temp["done_ids"]}}, smena, db["tasks"])

    text = (f"{'☀️' if smena==1 else '🌙'} <b>{smena}-Smena</b> — {fmt_date(temp['date'])}\n"
            f"💰 Hisoblangan: <b>{fmt_money(earn)} so'm</b>\n\n"
            f"Bajargan vazifalaringizni belgilang:")

    try:
        await cb.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=tasks_inline_kb(tasks, smena, temp["done_ids"], entry_key)
        )
    except Exception:
        pass
    await cb.answer()

@dp.callback_query(F.data.startswith("save:"))
async def save_smena(cb: types.CallbackQuery):
    uid = cb.from_user.id
    if uid not in temp_tasks:
        await cb.answer("Sessiya tugagan.", show_alert=True)
        return

    temp = temp_tasks[uid]
    db = load_db()
    smena = temp["smena"]
    date = temp["date"]

    tasks_state = {t["id"]: (t["id"] in temp["done_ids"]) for t in db["tasks"] if t["smena"] == smena}
    entry = {"workerId": temp["worker_id"], "tasks": tasks_state}

    if date not in db["journal"]:
        db["journal"][date] = {}
    db["journal"][date][f"s{smena}"] = entry
    save_db(db)

    earn = calc_earn(entry, smena, db["tasks"])
    del temp_tasks[uid]

    await cb.message.edit_text(
        f"✅ <b>Smena saqlandi!</b>\n\n"
        f"{'☀️' if smena==1 else '🌙'} {smena}-Smena — {fmt_date(date)}\n"
        f"💰 <b>{fmt_money(earn)} so'm</b> hisoblandi",
        parse_mode="HTML"
    )
    await cb.answer("✅ Saqlandi!")

# ══════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════

async def main():
    print("🤖 Zumar bot ishga tushdi...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
