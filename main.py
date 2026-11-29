import asyncio
import json
import logging
import os
import requests
from threading import Thread

from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters,
)

# ══════════════════════════════════════════════════════════════════════════
#  ⚙️  কনফিগারেশন — এই ৪টি জায়গা বদলান
# ══════════════════════════════════════════════════════════════════════════
BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable missing!")

ADMIN_USERNAME       = "@AHAD_VAI_S1"   # 👈 আপনার এডমিন ইউজারনেম (@ সহ)
DEFAULT_SIGNAL_CHAT_ID = -1005939365148       # 👈 গ্রুপ/চ্যানেলের ID (মাইনাস সহ)
AUTHORIZED_USERS     = [8164888241]              # 👈 আপনার টেলিগ্রাম ID (1005939365148)

HISTORY_URL = "https://draw.ar-lottery01.com/WinGo/WinGo_30S/GetHistoryIssuePage.json"
CONFIG_FILE = "rifu_config.json"

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ══════════════════════════════════════════════════════════════════════════
#  হেল্পার
# ══════════════════════════════════════════════════════════════════════════
BOLD_DIGITS = str.maketrans("0123456789", "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵")
def bnum(x):
    return str(x).translate(BOLD_DIGITS)

def is_authorized(uid):
    return not AUTHORIZED_USERS or uid in AUTHORIZED_USERS

def load_config():
    try:
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {"signal_chat_id": DEFAULT_SIGNAL_CHAT_ID}

def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f)

# ══════════════════════════════════════════════════════════════════════════
#  মেসেজ টেমপ্লেট
# ══════════════════════════════════════════════════════════════════════════
WELCOME_MSG = (
    "╔═════════════════╗\n"
    "║    🎊 START NOW 🎊  ║\n"
    "╠════════════════╣\n"
    "║👇 শুরু করতে বাটন চাপুন\n"
    "╠════════════════╣\n"
    "║🌟 আপনার অপেক্ষার\n"
    "║    অবসান হোক,\n"
    "║⚡ নতুন সম্ভাবনার\n"
    "║  সূচনা হোক।\n"
    "║🚀 এক ক্লিকেই শুরু হোক\n"
    "║    নতুন এক আনন্দময় যাত্রা!\n"
    "╚═════════════════╝"
)

PERMISSION_MSG = (
    "╔═══════ 🎯 ═══════╗\n"
    "║ ✨ নতুন পেজ নির্দেশনা ✨\n"
    "╠═══════════════╣\n"
    "║🚨 নতুন পেজে যাওয়ার জন্য\n"
    "║\n"
    "║🤝 অবশ্যই ভাইয়ের কাছ থেকে\n"
    "║    অনুমতি নিতে হবে।\n"
    "║\n"
    "║🔒 অনুমতি ছাড়া প্রবেশ নয়।\n"
    "╠════════════════╣\n"
    "║👑 এডমিন কানেক্ট\n"
    f"║ ➤ {ADMIN_USERNAME} ‏༄࿐\n"
    "╚═══════ 🎯 ══════╝"
)

def build_signal_msg(period, target, nums, pattern_name):
    target_disp = "𝗕𝗜𝗚" if target == "BIG" else "𝗦𝗠𝗔𝗟𝗟"
    nums_str = f"[{bnum(nums[0])}]<>[{bnum(nums[1])}]"
    return (
        "╭━━━━━━━━━━━━━━━━╮\n"
        "┃ 🎯 ꫝʜ 𝗩𝗜𝗣 𝗤𝗢𝗥𝗘 ‏༄࿐\n"
        "┃ 𝟭.𝟬𝟬𝟬-প্যাটার্ন সিগন্যাল\n"
        "┣━━━━━━━━━━━━━━━━┫\n"
        "┃ 📅 পিরিয়ড\n"
        f"┃ ➤ {bnum(period)}\n"
        "┃\n"
        f"┣ 🎯 লক্ষ্য ➤ {target_disp} ❮❮❮\n"
        "┃\n"
        f"┣ 🔢 সংখ্যা ➤ {nums_str}\n"
        "┃\n"
        "┣ 🧩 প্যাটার্ন\n"
        f"┃ ➤ {pattern_name}\n"
        "┣━━━━━━━━━━━━━━━━┫\n"
        "┃ ✅ 𝟵𝟴% নিশ্চিত\n"
        "╰━━━━━━━━━━━━━━━━╯"
    )

def build_result_msg(period, target, nums, pattern_name, actual, is_win):
    target_disp = "𝗕𝗜𝗚" if target == "BIG" else "𝗦𝗠𝗔𝗟𝗟"
    nums_str = f"[{bnum(nums[0])}]•[{bnum(nums[1])}]"
    if is_win:
        status_line = f"┣🎯 লক্ষ্য ➤ {target_disp} ➤ WIN ✅\n"
        nums_line   = f"┣🔢 সংখ্যা ➤ {nums_str} ❮❮ 𝗪𝗶𝗻🏆\n"
    else:
        status_line = f"┣🎯 লক্ষ্য ➤ {target_disp} ➤ LOSS ❌\n"
        nums_line   = f"┣🔢 সংখ্যা ➤ {nums_str} ❮❮ 𝗟𝗼𝘀𝘀🏆\n"
    return (
        "╭━━━━━━━━━━━━━━━━━╮\n"
        "┃ 🎯 ꫝʜ 𝗩𝗜𝗣 𝗤𝗢𝗥𝗘\n"
        "┃ 𝟭.𝟬𝟬𝟬-প্যাটার্ন সিগন্যাল\n"
        "┣━━━━━━━━━━━━━━━━━┫\n"
        "┃ 📅 পিরিয়ড\n"
        f"┃ ➤ {bnum(period)}\n"
        "┃\n"
        f"{status_line}"
        "┃\n"
        f"{nums_line}"
        "┃\n"
        "┣🧩 প্যাটার্ন\n"
        f"┃ ➤ {pattern_name}\n"
        "┣━━━━━━━━━━━━━━━━━┫\n"
        "┃ ✅ 𝟵𝟴% নিশ্চিত\n"
        "╰━━━━━━━━━━━━━━━━━╯"
    )

# ══════════════════════════════════════════════════════════════════════════
#  🧠 প্রেডিকশন লজিক (HTML ফাইল থেকে ১:১ কপি)
# ══════════════════════════════════════════════════════════════════════════
def generate_prediction(history_list):
    """
    history_list[0] = সর্বশেষ রেজাল্ট
    trend[0] = সর্বশেষ, trend[1] = তার আগের, trend[2] = তার আগের
    """
    trend = []
    for item in history_list[:3]:
        num = int(item["number"])
        trend.append("BIG" if num >= 5 else "SMALL")

    if trend[0] == trend[1]:
        # RIFU TRICK — পরেরটা opposite হবে
        target = "SMALL" if trend[0] == "BIG" else "BIG"
        pattern_name = "𝟮𝟬. 𝟯-𝟯 ট্রিপল ক্যাসকেড"
    else:
        # RIFU SURESHOT — ট্রেন্ড ফলো
        target = trend[0]
        pattern_name = "𝟮𝟬. ট্রেন্ড ফলো"

    # ULTA LOGIC — HTML এর মতোই opposite নাম্বার দেখাবে
    if target == "BIG":
        nums = [0, 2]      # BIG আসবে → ছোট নাম্বার দেখাবে
    else:
        nums = [7, 9]      # SMALL আসবে → বড় নাম্বার দেখাবে

    return target, nums, pattern_name

# ══════════════════════════════════════════════════════════════════════════
#  API
# ══════════════════════════════════════════════════════════════════════════
def fetch_history():
    r = requests.get(HISTORY_URL, timeout=10)
    data = r.json()
    if data.get("code") != 0:
        return []
    return data["data"]["list"]

async def wait_for_result(period, max_wait=75):
    for _ in range(max_wait // 3):
        await asyncio.sleep(3)
        try:
            for item in fetch_history():
                if str(item["issueNumber"]) == str(period):
                    return int(item["number"])
        except Exception:
            pass
    return None

# ══════════════════════════════════════════════════════════════════════════
#  🚀 সিগন্যাল ইঞ্জিন (অটো লুপ)
# ══════════════════════════════════════════════════════════════════════════
async def engine_loop(context: ContextTypes.DEFAULT_TYPE):
    bot = context.bot
    while context.bot_data.get("engine_running"):
        try:
            chat_id = load_config()["signal_chat_id"]
            lst = fetch_history()
            if not lst:
                await asyncio.sleep(5)
                continue

            latest_period = str(lst[0]["issueNumber"])
            next_period   = str(int(latest_period) + 1)

            # এই ট্রানজিশনে আগেই সিগন্যাল পাঠানো হয়েছে?
            if context.bot_data.get("last_signal_period") == latest_period:
                await asyncio.sleep(2)
                continue

            target, nums, pattern = generate_prediction(lst)

            # সিগন্যাল পাঠাও
            try:
                await bot.send_message(chat_id, build_signal_msg(next_period, target, nums, pattern))
            except Exception as e:
                logger.error(f"Signal send failed: {e}")
                context.bot_data["last_signal_period"] = latest_period
                await asyncio.sleep(5)
                continue

            context.bot_data["last_signal_period"] = latest_period

            # রেজাল্টের অপেক্ষা
            actual_num = await wait_for_result(next_period)
            if actual_num is None:
                try:
                    await bot.send_message(chat_id, f"⚠️ Period {next_period} result timeout.")
                except Exception:
                    pass
                continue

            actual = "BIG" if actual_num >= 5 else "SMALL"
            is_win = (target == actual)

            await bot.send_message(
                chat_id,
                build_result_msg(next_period, target, nums, pattern, actual, is_win)
            )

        except Exception as e:
            logger.error(f"Engine error: {e}")

        await asyncio.sleep(3)

# ══════════════════════════════════════════════════════════════════════════
#  হ্যান্ডলার
# ══════════════════════════════════════════════════════════════════════════
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_authorized(uid):
        await update.message.reply_text(PERMISSION_MSG)
        return

    keyboard = [
        [InlineKeyboardButton("START ✅", callback_data="start_engine")],
        [InlineKeyboardButton("STOP ❌",  callback_data="stop_engine")],
    ]
    await update.message.reply_text(WELCOME_MSG, reply_markup=InlineKeyboardMarkup(keyboard))

async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        await update.message.reply_text(PERMISSION_MSG); return
    context.bot_data["engine_running"] = False
    await update.message.reply_text("🛑 Engine stopped.")

async def cmd_setchat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        await update.message.reply_text(PERMISSION_MSG); return

    if not context.args:
        cfg = load_config()
        await update.message.reply_text(
            f"📌 Current signal chat ID: `{cfg['signal_chat_id']}`\n"
            "ব্যবহার: `/setchat -1001234567890`",
            parse_mode="Markdown",
        )
        return

    try:
        new_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ভুল ID। মাইনাস সহ নাম্বার দিন (যেমন -1001234567890)।")
        return

    save_config({"signal_chat_id": new_id})
    await update.message.reply_text(f"✅ সিগন্যাল চ্যাট ID সেট হয়েছে: `{new_id}`", parse_mode="Markdown")

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if not is_authorized(q.from_user.id):
        await q.message.reply_text(PERMISSION_MSG)
        return

    if q.data == "start_engine":
        if context.bot_data.get("engine_running"):
            await q.message.reply_text("⚠️ Engine already running!")
            return
        chat_id = load_config()["signal_chat_id"]
        context.bot_data["engine_running"] = True
        context.bot_data["last_signal_period"] = None
        asyncio.create_task(engine_loop(context))
        await q.message.reply_text(
            f"✅ Engine started!\nপ্রতি ৩০ সেকেন্ডে সিগন্যাল যাবে → `{chat_id}`",
            parse_mode="Markdown",
        )

    elif q.data == "stop_engine":
        context.bot_data["engine_running"] = False
        await q.message.reply_text("🛑 Engine stopped.")

async def catch_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """অননুমোদিত ইউজার যেকোনো মেসেজ দিলে permission দেখাবে, ভিতরে ঢুকতে পারবে না।"""
    if not is_authorized(update.effective_user.id):
        await update.message.reply_text(PERMISSION_MSG)

# ══════════════════════════════════════════════════════════════════════════
#  Render Keep-Alive
# ══════════════════════════════════════════════════════════════════════════
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "RIFU VIP QORE BOT is running ✅"

def keep_alive():
    Thread(target=lambda: flask_app.run(host="0.0.0.0", port=8080), daemon=True).start()

# ══════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════
def main():
    keep_alive()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("stop",  cmd_stop))
    app.add_handler(CommandHandler("setchat", cmd_setchat))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, catch_all))

    logger.info("🚀 RIFU VIP QORE bot চালু হয়েছে...")
    app.run_polling()

if __name__ == "__main__":
    main()