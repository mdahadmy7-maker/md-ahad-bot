import asyncio
import json
import logging
import os
import time
import httpx
from urllib.parse import quote
from threading import Thread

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

def get_result_val(item):
    """API থেকে আসা ডাটা সেফলি হ্যান্ডেল করে (1,2,3,4,5 কে যোগ করে)"""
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

def build_result_msg(period, target, nums, pattern, is_win):
    target_disp = "𝗕𝗜𝗚" if target == "BIG" else "𝗦𝗠𝗔𝗟𝗟"
    status_txt = "WIN ✅" if is_win else "LOSS ❌"
    suffix_txt = "𝗪𝗶𝗻🏆" if is_win else "𝗟𝗼𝘀𝘀🏆"
    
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
        f"┣🔢 সংখ্যা ➤ [{bnum(nums[0])}]•{{{bnum(nums[1])} ❮❮ {suffix_txt}\n"
        "┃\n"
        "┣🧩 প্যাটার্ন\n"
        f"┃ ➤ {pattern}\n"
        "┣━━━━━━━━━━━━━━━━━┫\n"
        "┃ ✅ 𝟵𝟴% নিশ্চিত\n"
        "╰━━━━━━━━━━━━━━━━━╯"
    )

# ══════════════════════════════════════════════════════════════════════════
#  🧠 HTML লজিক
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
#  API (Async Request + Proxy Fallback)
# ══════════════════════════════════════════════════════════════════════════
async def fetch_history():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    }
    
    # ১. সরাসরি API, ২. অলঅরিজিনস প্রক্সি, ৩. কর্সপ্রক্সি
    urls = [
        HISTORY_URL + "?t=" + str(int(time.time() * 1000)),
        f"https://api.allorigins.win/raw?url={quote(HISTORY_URL)}",
        f"https://corsproxy.io/?{quote(HISTORY_URL)}"
    ]
    
    for url in urls:
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(url, headers=headers, timeout=8)
                if r.status_code == 200:
                    data = r.json()
                    if data.get("code") == 0:
                        return data["data"]["list"]
        except Exception:
            continue # যদি একটি ফেইল করে, পরেরটি ট্রাই করবে
            
    return []

# ══════════════════════════════════════════════════════════════════════════
#  🚀 সিগন্যাল ইঞ্জিন
# ══════════════════════════════════════════════════════════════════════════
async def engine_loop(context: ContextTypes.DEFAULT_TYPE):
    chat_id = DEFAULT_SIGNAL_CHAT_ID
    
    # ১. শুরুতে প্রস্তুতি মেসেজ
    try:
        await context.bot.send_message(chat_id, PREPARATION_MSG)
    except Exception as e:
        logger.error(f"Failed to send preparation: {e}")
    
    last_period = None
    api_error_sent = False

    while context.bot_data.get("engine_running"):
        try:
            lst = await fetch_history()
            
            if not lst:
                if not api_error_sent:
                    api_error_sent = True
                    try:
                        await context.bot.send_message(chat_id, "⚠️ গেম সার্ভার থেকে ডাটা পাওয়া যাচ্ছে না। বট বার বার চেষ্টা করছে...")
                    except: pass
                await asyncio.sleep(3)
                continue
            
            api_error_sent = False
            latest_period = str(lst[0]["issueNumber"])
            
            if latest_period != last_period:
                last_period = latest_period
                next_period = str(int(latest_period) + 1)

                target, nums, pattern = generate_prediction(lst)

                # ২. সিগন্যাল পাঠানো
                try:
                    await context.bot.send_message(chat_id, build_signal_msg(next_period, target, nums, pattern))
                except Exception as e:
                    logger.error(f"Signal send failed: {e}")

                # ৩. টাইমার হিসাব (ঠিক HTML এর মতো)
                current_sec = int(time.time()) % 30
                wait_time = 30 - current_sec + 3 # ৩ সেকেন্ড বাফার
                await asyncio.sleep(wait_time)

                if not context.bot_data.get("engine_running"):
                    break
                
                # ৪. রেজাল্ট চেক (সর্বোচ্চ ৫ বার চেষ্টা করবে)
                actual_num = None
                for _ in range(5):
                    new_lst = await fetch_history()
                    for item in new_lst:
                        if str(item["issueNumber"]) == next_period:
                            actual_num = get_result_val(item)
                            break
                    if actual_num is not None:
                        break
                    await asyncio.sleep(2)
                
                # ৫. WIN/LOSS মেসেজ
                if actual_num is not None:
                    actual = "BIG" if actual_num >= 5 else "SMALL"
                    is_win = (target == actual)
                    try:
                        await context.bot.send_message(chat_id, build_result_msg(next_period, target, nums, pattern, is_win))
                    except Exception as e:
                        logger.error(f"Result send failed: {e}")
                else:
                    try:
                        await context.bot.send_message(chat_id, f"⚠️ Period {next_period} result timeout.")
                    except: pass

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
            return
        
        context.bot_data["engine_running"] = True
        
        # "✅ ইঞ্জিন চালু হয়েছে" মেসেজ বাদ দেওয়া হয়েছে। সরাসরি টাস্ক চালু হবে।
        task = asyncio.create_task(engine_loop(context))
        context.bot_data["engine_task"] = task

    elif q.data == "stop_engine":
        if not context.bot_data.get("engine_running"):
            return
            
        context.bot_data["engine_running"] = False
        task = context.bot_data.get("engine_task")
        if task:
            task.cancel()
            
        await q.message.reply_text("🛑 ইঞ্জিন বন্ধ করা হয়েছে।")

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
    Thread(target=lambda: flask_app.run(host="0.0.0.0", port=8080), daemon=True).start()

def main():
    keep_alive()
    app = Application.builder().token(BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, catch_all))

    logger.info("🚀 RIFU VIP QORE bot চালু হয়েছে...")
    app.run_polling()

if __name__ == "__main__":
    main()