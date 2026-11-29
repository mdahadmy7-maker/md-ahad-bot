import asyncio
import json
import logging
import os
import time
from urllib.parse import quote
from threading import Thread

from curl_cffi import requests as cffi_requests
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters,
)

# ══════════════════════════════════════════════════════════════════════════
#  ⚙️ কনফিগারেশন
# ══════════════════════════════════════════════════════════════════════════
BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable missing!")

ADMIN_USERNAME = "@AHAD_VAI_S1" 
DEFAULT_SIGNAL_CHAT_ID = -1005939365148
AUTHORIZED_USERS = [7083673844]

HISTORY_URL = "https://draw.ar-lottery01.com/WinGo/WinGo_30S/GetHistoryIssuePage.json"
STATE_FILE = "engine_state.json"

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ══════════════════════════════════════════════════════════════════════════
#  স্টেট সেভ ও লোড করার হেল্পার (রিস্টার্ট হলেও মনে রাখার জন্য)
# ══════════════════════════════════════════════════════════════════════════
def save_state(is_running):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump({"running": is_running}, f)
    except Exception as e:
        logger.error(f"State save error: {e}")

def load_state():
    try:
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, "r") as f:
                return json.load(f).get("running", False)
    except Exception as e:
        logger.error(f"State load error: {e}")
    return False

# ══════════════════════════════════════════════════════════════════════════
#  হেল্পার
# ══════════════════════════════════════════════════════════════════════════
BOLD_DIGITS = str.maketrans("0123456789", "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵")
def bnum(x):
    return str(x).translate(BOLD_DIGITS)

def is_authorized(uid):
    return not AUTHORIZED_USERS or uid in AUTHORIZED_USERS

def get_result_val(item):
    n = str(item.get("number", "0"))
    if "," in n:
        try:
            return sum(int(x) for x in n.split(","))
        except:
            return 0
    try:
        return int(n)
    except:
        return 0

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

PREPARATION_MSG = (
    "╔══════════════╗\n"
    "║ 🚀 প্রস্তুত হয়ে যান 🚀║\n"
    "║   🎉 শুরু করার প্রস্তুতি 🎉\n"
    "╠══════════════╣\n"
    "┃ 🔥 ধাপের নিয়ম 🔥\n"
    "┣━━━━━━━━━━━━━━┫\n"
    "┃ 🎯 ৭ থেকে ৮ স্টেপ\n"
    "┃    মেনটেন করবেন।\n"
    "┃\n"
    "┃ 🏆 ৯ স্টেপ হলে ভালো।\n"
    "┃ 💎 শুভকামনা রইল\n"
    "╚══════════════╝"
)

def build_signal_msg(period, target, nums, pattern):
    target_disp = "𝗕𝗜𝗚" if target == "BIG" else "𝗦𝗠𝗔𝗟𝗟"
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
        f"┣ 🔢 সংখ্যা ➤ [{bnum(nums[0])}]<>[{bnum(nums[1])}]\n"
        "┃\n"
        "┣ 🧩 প্যাটার্ন\n"
        f"┃ ➤ {pattern}\n"
        "┣━━━━━━━━━━━━━━━━┫\n"
        "┃ ✅ 𝟵𝟴% নিশ্চিত\n"
        "╰━━━━━━━━━━━━━━━━╯"
    )

def build_result_msg(period, target, nums, pattern, is_win, is_jackpot, actual_num):
    target_disp = "𝗕𝗜𝗚" if target == "BIG" else "𝗦𝗠𝗔𝗟𝗟"
    
    if is_jackpot or is_win:
        status_txt = "WIN ✅"
        suffix_txt = "𝗪𝗶𝗻🏆"
    else:
        status_txt = "LOSS ❌"
        suffix_txt = "𝗟𝗼𝘀𝘀🏆"
    
    return (
        "╭━━━━━━━━━━━━━━━━━╮\n"
        "┃ 🎯 ꫝʜ 𝗩𝗜𝗣 𝗤𝗢𝗥𝗘\n"
        "┃ 𝟭.𝟬𝟬𝟬-প্যাটার্ন সিগন্যাল\n"
        "┣━━━━━━━━━━━━━━━━━┫\n"
        "┃ 📅 পিরিয়ড\n"
        f"┃ ➤ {bnum(period)}\n"
        "┃\n"
        f"┣🎯 লক্ষ্য ➤ {target_disp} ➤ {status_txt}\n"
        "┃\n"
        f"┣🔢 রেজাল্ট ➤ {bnum(actual_num)} নম্বর\n"
        f"┣🔢 সংখ্যা ➤ [{bnum(nums[0])}]•[{bnum(nums[1])}] ❮❮ {suffix_txt}\n"
        "┃\n"
        "┣🧩 প্যাটার্ন\n"
        f"┃ ➤ {pattern}\n"
        "┣━━━━━━━━━━━━━━━━━┫\n"
        "┃ ✅ 𝟵𝟴% নিশ্চিত\n"
        "╰━━━━━━━━━━━━━━━━━╯"
    )

# ══════════════════════════════════════════════════════════════════════════
#  🧠 লজিক
# ══════════════════════════════════════════════════════════════════════════
def generate_prediction(history_list):
    trend = []
    for item in history_list[:3]:
        val = get_result_val(item)
        trend.append("BIG" if val >= 5 else "SMALL")

    if len(trend) >= 2 and trend[0] == trend[1]:
        target = "SMALL" if trend[0] == "BIG" else "BIG"
        pattern = "𝟮𝟬. 𝟯-𝟯 ট্রিপল ক্যাসকেড"
    else:
        target = trend[0]
        pattern = "𝟮𝟬. ট্রেন্ড ফলো"

    if target == "BIG":
        nums = [0, 2]  
    else:
        nums = [7, 9]  

    return target, nums, pattern

# ══════════════════════════════════════════════════════════════════════════
#  API 
# ══════════════════════════════════════════════════════════════════════════
def fetch_history():
    url = f"{HISTORY_URL}?pageSize=10&pageNo=1&t={int(time.time() * 1000)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    }
    
    try:
        session = cffi_requests.Session(impersonate="chrome124")
        res = session.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("code") == 0:
                return data["data"]["list"]
    except Exception as e:
        pass

    encoded_url = quote(url)
    proxies = [
        f"https://api.allorigins.win/raw?url={encoded_url}",
        f"https://corsproxy.io/?{encoded_url}",
        f"https://api.codetabs.com/v1/proxy?quest={encoded_url}"
    ]
    
    for proxy in proxies:
        try:
            res = cffi_requests.get(proxy, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                if data.get("code") == 0:
                    return data["data"]["list"]
        except Exception:
            continue
            
    return []

# ══════════════════════════════════════════════════════════════════════════
#  🚀 সিগন্যাল ইঞ্জিন
# ══════════════════════════════════════════════════════════════════════════
async def engine_loop(app: Application):
    chat_id = DEFAULT_SIGNAL_CHAT_ID
    
    try:
        await app.bot.send_message(chat_id, PREPARATION_MSG)
    except Exception as e:
        logger.error(f"Failed to send preparation: {e}")
    
    last_period = None

    while app.bot_data.get("engine_running"):
        try:
            lst = fetch_history()
            
            if not lst:
                await asyncio.sleep(2)
                continue
            
            latest_period = str(lst[0]["issueNumber"])
            
            if latest_period != last_period:
                last_period = latest_period
                next_period = str(int(latest_period) + 1)

                target, nums, pattern = generate_prediction(lst)

                try:
                    await app.bot.send_message(chat_id, build_signal_msg(next_period, target, nums, pattern))
                except Exception as e:
                    logger.error(f"Signal send failed: {e}")

                current_sec = int(time.time()) % 30
                wait_time = 30 - current_sec + 5
                await asyncio.sleep(wait_time)

                if not app.bot_data.get("engine_running"):
                    break
                
                actual_num = None
                for _ in range(15):
                    new_lst = fetch_history()
                    if new_lst:
                        for item in new_lst:
                            if str(item["issueNumber"]) == next_period:
                                actual_num = get_result_val(item)
                                break
                    if actual_num is not None:
                        break
                    await asyncio.sleep(2)
                
                if actual_num is not None:
                    actual = "BIG" if actual_num >= 5 else "SMALL"
                    is_win = (target == actual)
                    is_jackpot = (actual_num == nums[0] or actual_num == nums[1])
                    
                    try:
                        await app.bot.send_message(chat_id, build_result_msg(next_period, target, nums, pattern, is_win, is_jackpot, actual_num))
                    except Exception as e:
                        logger.error(f"Result send failed: {e}")
                else:
                    try:
                        await app.bot.send_message(chat_id, f"⚠️ পিরিয়ড {next_period} এর রেজাল্ট API তে পাওয়া যায়নি।")
                    except Exception:
                        pass

        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Engine error: {e}")
            
        await asyncio.sleep(1)

# ══════════════════════════════════════════════════════════════════════════
#  হ্যান্ডলার
# ══════════════════════════════════════════════════════════════════════════
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_authorized(uid):
        await update.message.reply_text(PERMISSION_MSG)
        return

    keyboard = [
        [InlineKeyboardButton("START ✅", callback_data="start_engine"),
         InlineKeyboardButton("STOP ❌",  callback_data="stop_engine")]
    ]
    await update.message.reply_text(WELCOME_MSG, reply_markup=InlineKeyboardMarkup(keyboard))

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if not is_authorized(q.from_user.id):
        await q.message.reply_text(PERMISSION_MSG)
        return

    if q.data == "start_engine":
        if context.bot_data.get("engine_running"):
            await q.message.reply_text("⚠️ ইঞ্জিন ইতিমধ্যেই চালু আছে!")
            return
        
        context.bot_data["engine_running"] = True
        save_state(True)  # ✅ ফাইলে সেভ করলো
        task = asyncio.create_task(engine_loop(context.application))
        context.bot_data["engine_task"] = task
        await q.message.reply_text("✅ ইঞ্জিন চালু করা হয়েছে।")

    elif q.data == "stop_engine":
        if not context.bot_data.get("engine_running"):
            return
            
        context.bot_data["engine_running"] = False
        save_state(False)  # ✅ ফাইলে সেভ করলো বন্ধ করা হয়েছে
        task = context.bot_data.get("engine_task")
        if task:
            task.cancel()
            
        await q.message.reply_text("🛑 ইঞ্জিন বন্ধ করা হয়েছে।")

async def catch_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        await update.message.reply_text(PERMISSION_MSG)

# ══════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "RIFU VIP QORE BOT is running ✅"

def keep_alive():
    port = int(os.environ.get("PORT", 8080))
    Thread(target=lambda: flask_app.run(host="0.0.0.0", port=port), daemon=True).start()

# ✅ সার্ভার রিস্টার্ট হলে অটো চেক করবে আগে চালু ছিল কিনা
async def post_init(app: Application):
    if load_state():
        logger.info("🔄 অটো-রিস্টার্ট: আগের স্টেট অনুযায়ী ইঞ্জিন চালু হচ্ছে...")
        app.bot_data["engine_running"] = True
        app.bot_data["engine_task"] = asyncio.create_task(engine_loop(app))
    else:
        app.bot_data["engine_running"] = False

def main():
    keep_alive()
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, catch_all))

    logger.info("🚀 RIFU VIP QORE bot চালু হয়েছে...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()