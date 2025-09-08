import os
import random
import sqlite3
import asyncio
from datetime import datetime, timedelta
from pyrogram import Client, filters
from pyrogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, Message
)

# ================== CONFIG ==================
API_ID = 28161355
API_HASH = "6a3684bb6f8229f9a8128adeb021c8bb"
BOT_TOKEN = "8231830954:AAHzHri8czgaxBtA2O4u048_eI_-7_PTCVE"
ADMIN_ID = 8229188880
ADMIN_USERNAME = "@Natak64"

# ================== IMAGES / FILES ==================
ANIME_WELCOME_IMAGES = ["anime1.jpg", "anime2.jpg", "anime3.jpg"]  # Ensure these exist

# ================== DATABASE ==================
DB_FILE = "anime_bot.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    points INTEGER DEFAULT 5,
                    unlimited INTEGER DEFAULT 0,
                    unlimited_expiry TEXT,
                    referrals INTEGER DEFAULT 0
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS videos (
                    file_id TEXT PRIMARY KEY
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    username TEXT,
                    file_id TEXT,
                    plan TEXT,
                    status TEXT DEFAULT 'pending',
                    timestamp TEXT
                )""")
    c.execute("""CREATE TABLE IF NOT EXISTS bot_config (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )""")
    conn.commit()
    conn.close()

# ================== QR CODE MANAGEMENT ==================
def save_qr_code(file_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO bot_config (key, value) VALUES (?, ?)", ("qr_code", file_id))
    conn.commit()
    conn.close()

def get_qr_code():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT value FROM bot_config WHERE key = ?", ("qr_code",))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

# ================== USER / VIDEO FUNCTIONS ==================
def get_user(uid):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    row = c.fetchone()
    if not row:
        c.execute("INSERT INTO users (user_id) VALUES (?)", (uid,))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id=?", (uid,))
        row = c.fetchone()
    conn.close()
    return {
        "user_id": row[0],
        "points": row[1],
        "unlimited": bool(row[2]),
        "unlimited_expiry": datetime.fromisoformat(row[3]) if row[3] else None,
        "referrals": row[4]
    }

def update_user(uid, points=None, unlimited=None, unlimited_expiry=None, referrals=None):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    if points is not None:
        c.execute("UPDATE users SET points=? WHERE user_id=?", (points, uid))
    if unlimited is not None:
        c.execute("UPDATE users SET unlimited=? WHERE user_id=?", (1 if unlimited else 0, uid))
    if unlimited_expiry is not None:
        c.execute("UPDATE users SET unlimited_expiry=? WHERE user_id=?",
                  (unlimited_expiry.isoformat() if unlimited_expiry else None, uid))
    if referrals is not None:
        c.execute("UPDATE users SET referrals=? WHERE user_id=?", (referrals, uid))
    conn.commit()
    conn.close()

def add_video(file_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO videos (file_id) VALUES (?)", (file_id,))
    conn.commit()
    conn.close()

def get_videos():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT file_id FROM videos")
    videos = [row[0] for row in c.fetchall()]
    conn.close()
    return videos

def save_payment(user_id, username, file_id, plan):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO payments (user_id, username, file_id, plan, status, timestamp) VALUES (?,?,?,?,?,?)",
              (user_id, username, file_id, plan, "pending", datetime.now().isoformat()))
    conn.commit()
    conn.close()

def update_payment_status(payment_id, status):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE payments SET status=? WHERE id=?", (status, payment_id))
    conn.commit()
    conn.close()

def is_unlimited_active(user):
    if user["unlimited"] and user["unlimited_expiry"]:
        if datetime.now() < user["unlimited_expiry"]:
            return True
        else:
            update_user(user["user_id"], unlimited=False, unlimited_expiry=None)
    return False

# ================== INIT ==================
init_db()
app = Client("anime_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
video_last_time = {}
user_selected_plan = {}
admin_action_state = {}

# ================== START ==================
@app.on_message(filters.command("start") & filters.private)
async def start(client, message: Message):
    user = get_user(message.from_user.id)
    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        ref_id = int(args[1])
        if ref_id != message.from_user.id:
            ref_user = get_user(ref_id)
            update_user(ref_id, points=ref_user["points"] + 20, referrals=ref_user["referrals"] + 1)
            await client.send_message(ref_id, "🎁 You earned 20 points from referral!")

    photo = random.choice(ANIME_WELCOME_IMAGES)
    buttons = [
        [KeyboardButton("🎬 Watch Video"), KeyboardButton("🎁 Buy Plan")],
        [KeyboardButton("👥 Refer & Earn"), KeyboardButton("📜 My Balance")],
    ]
    if message.from_user.id == ADMIN_ID:
        buttons.append([KeyboardButton("💼 Admin Panel")])

    await client.send_photo(
        chat_id=message.chat.id,
        photo=photo,
        caption=f"👋 Hello {message.from_user.first_name}!\n🎁 You received 5 free points.\n\n📌 Select an option below:",
        reply_markup=ReplyKeyboardMarkup(buttons, resize_keyboard=True)
    )

# ================== REFER & EARN ==================
@app.on_message(filters.regex("👥 Refer & Earn") & filters.private)
async def refer_earn(client, message):
    user_id = message.from_user.id
    bot_username = (await client.get_me()).username
    referral_link = f"https://t.me/{bot_username}?start={user_id}"
    text = f"👥 Refer & Earn Program\n\n🔗 Share this link:\n{referral_link}\n🎁 You and your friend get 20 points!"
    photo = random.choice(ANIME_WELCOME_IMAGES)
    await client.send_photo(message.chat.id, photo, caption=text)

# ================== MY BALANCE ==================
@app.on_message(filters.regex("📜 My Balance") & filters.private)
async def my_balance(client, message):
    user = get_user(message.from_user.id)
    balance_text = f"💰 Points: {user['points']}\n"
    if is_unlimited_active(user):
        balance_text += f"♾ Unlimited active until: {user['unlimited_expiry'].strftime('%Y-%m-%d %H:%M')}"
    else:
        balance_text += "♾ Unlimited: Not active"
    photo = random.choice(ANIME_WELCOME_IMAGES)
    await client.send_photo(message.chat.id, photo, caption=balance_text)

# ================== BUY PLAN ==================
@app.on_message(filters.regex("🎁 Buy Plan") & filters.private)
async def buy_plan(client, message):
    qr_code_file_id = get_qr_code()
    if not qr_code_file_id:
        await message.reply_text("⚠ Error: QR code not set by admin. Please contact @Natak64.")
        return
    text = "💳 Select a plan and upload screenshot after payment:"
    buttons = [
        [InlineKeyboardButton("20 Points – ₹5", callback_data="plan_20points")],
        [InlineKeyboardButton("40 Points – ₹10", callback_data="plan_40points")],
        [InlineKeyboardButton("Unlimited 1 Week – ₹49", callback_data="plan_1week")],
        [InlineKeyboardButton("Unlimited 1 Month – ₹99", callback_data="plan_1month")]
    ]
    await client.send_photo(message.chat.id, qr_code_file_id, caption=text, reply_markup=InlineKeyboardMarkup(buttons))

# ================== SET QR CODE (ADMIN) ==================
@app.on_message(filters.command("setqr") & filters.private & filters.user(ADMIN_ID))
async def set_qr_code(client, message: Message):
    if not message.photo:
        await message.reply_text("⚠ Please send a photo of the QR code.")
        return
    file_id = message.photo.file_id
    save_qr_code(file_id)
    await message.reply_text("✅ QR code updated successfully!")

# ================== HANDLE PLAN CALLBACK ==================
@app.on_callback_query(filters.regex("^plan_"))
async def handle_plan(client, callback_query):
    uid = callback_query.from_user.id
    plan = callback_query.data
    user_selected_plan[uid] = plan
    await callback_query.message.reply_text("📸 Please upload your payment screenshot now.")
    await callback_query.answer()

# ================== HANDLE PAYMENT SCREENSHOT ==================
@app.on_message((filters.photo | filters.document) & filters.private)
async def handle_screenshot(client, message):
    uid = message.from_user.id
    if uid not in user_selected_plan:
        return
    plan = user_selected_plan.pop(uid)
    file_id = message.photo.file_id if message.photo else message.document.file_id
    save_payment(uid, message.from_user.username, file_id, plan)

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id FROM payments WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,))
    payment_id = c.fetchone()[0]
    conn.close()

    buttons = [[
        InlineKeyboardButton("✅ Approve", callback_data=f"approve_{payment_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"reject_{payment_id}")
    ]]
    await client.send_photo(ADMIN_ID, file_id,
        caption=f"💰 New Payment Request\n👤 @{message.from_user.username}\n🆔 {uid}\n📦 {plan}\nApprove?",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    await message.reply_text("⏳ Payment submitted. Waiting for admin approval.")

# ================== HANDLE ADMIN APPROVE/REJECT ==================
@app.on_callback_query(filters.regex("^(approve|reject)_"))
async def handle_admin_action(client, callback_query):
    action, payment_id = callback_query.data.split("_")
    payment_id = int(payment_id)

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT user_id, plan FROM payments WHERE id=?", (payment_id,))
    row = c.fetchone()
    if not row:
        await callback_query.answer("⚠ Payment not found!", show_alert=True)
        conn.close()
        return
    uid, plan_name = row

    user = get_user(uid)
    if action == "approve":
        if plan_name == "plan_20points": update_user(uid, points=user["points"] + 20)
        elif plan_name == "plan_40points": update_user(uid, points=user["points"] + 40)
        elif plan_name == "plan_1week": update_user(uid, unlimited=True, unlimited_expiry=datetime.now()+timedelta(days=7))
        elif plan_name == "plan_1month": update_user(uid, unlimited=True, unlimited_expiry=datetime.now()+timedelta(days=30))
        c.execute("UPDATE payments SET status='approved' WHERE id=?", (payment_id,))
        await client.send_message(uid, "✅ Payment approved!")
    else:
        c.execute("UPDATE payments SET status='rejected' WHERE id=?", (payment_id,))
        await client.send_message(uid, "❌ Payment rejected!")
    conn.commit()
    conn.close()

    await callback_query.message.reply_text(f"{action.upper()} processed for user {uid}.")
    await callback_query.answer()

# ================== WATCH VIDEO ==================
async def delete_video_after(client, chat_id, message_id):
    await asyncio.sleep(300)
    try:
        await client.delete_messages(chat_id, message_id)
    except:
        pass

@app.on_message(filters.regex("🎬 Watch Video") & filters.private)
async def watch_video(client, message: Message):
    uid = message.from_user.id
    user = get_user(uid)

    unlimited_active = is_unlimited_active(user)
    now = datetime.now()
    last_time = video_last_time.get(uid)
    if last_time and (now - last_time).total_seconds() < 5:
        await message.reply_text("⏳ Please wait a few seconds before watching another video.")
        return

    if not unlimited_active and user["points"] <= 0:
        await message.reply_text("❌ You don't have enough points! Buy a plan to continue watching.")
        return

    videos = get_videos()
    if not videos:
        await message.reply_text("⚠ No videos available at the moment.")
        return

    video_file_id = random.choice(videos)
    sent_message = await client.send_video(
        chat_id=message.chat.id,
        video=video_file_id,
        protect_content=True
    )

    if not unlimited_active:
        new_points = user["points"] - 1
        update_user(uid, points=new_points)
        await client.send_message(uid, f"✅ Video watched! 1 point deducted.\n💰 Remaining Points: {new_points}")

    video_last_time[uid] = now

    if hasattr(sent_message, "message_id"):
        asyncio.create_task(delete_video_after(client, message.chat.id, sent_message.message_id))

# ================== ADMIN PANEL ==================
@app.on_message(filters.regex("💼 Admin Panel") & filters.private)
async def admin_panel(client, message):
    if message.from_user.id != ADMIN_ID:
        return
    buttons = [
        [InlineKeyboardButton("📊 View Stats", callback_data="admin_stats")],
        [InlineKeyboardButton("➕ Add Points", callback_data="admin_add_points")],
        [InlineKeyboardButton("➖ Remove Points", callback_data="admin_remove_points")],
        [InlineKeyboardButton("📣 Broadcast Message", callback_data="admin_broadcast")],
        [InlineKeyboardButton("🎬 Manage Videos", callback_data="admin_videos")]
    ]
    await message.reply_text("💼 Admin Panel – Choose an action:", reply_markup=InlineKeyboardMarkup(buttons))

@app.on_callback_query(filters.regex("^admin_"))
async def handle_admin_panel(client, callback_query):
    action = callback_query.data
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("⚠ Not authorized!", show_alert=True)
        return

    if action == "admin_stats":
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM users")
        total_users = c.fetchone()[0]
        c.execute("SELECT SUM(points) FROM users")
        total_points = c.fetchone()[0] or 0
        c.execute("SELECT COUNT(*) FROM payments WHERE status='pending'")
        pending_payments = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM videos")
        total_videos = c.fetchone()[0]
        conn.close()
        text = f"📊 Bot Stats:\n\n👥 Total Users: {total_users}\n💰 Total Points: {total_points}\n⏳ Pending Payments: {pending_payments}\n🎬 Total Videos: {total_videos}"
        await callback_query.message.reply_text(text)

    elif action in ["admin_add_points", "admin_remove_points"]:
        admin_action_state[callback_query.from_user.id] = action
        await callback_query.message.reply_text("📌 Send in format: `user_id points` (e.g., `123456789 10`)")

    elif action == "admin_broadcast":
        admin_action_state[callback_query.from_user.id] = action
        await callback_query.message.reply_text("📢 Send the message to broadcast to all users.")

    elif action == "admin_videos":
        videos = get_videos()
        total_videos = len(videos)
        buttons = [
            [InlineKeyboardButton("📋 List Videos", callback_data="admin_list_videos")],
            [InlineKeyboardButton("❌ Delete Video", callback_data="admin_delete_video")]
        ]
        text = f"🎬 Video Management\n\n📦 Total Videos: {total_videos}\n\n📥 Send a video here to add it."
        await callback_query.message.reply_text(text, reply_markup=InlineKeyboardMarkup(buttons))

    await callback_query.answer()

# ================== ADMIN VIDEO MANAGEMENT ==================
@app.on_message(filters.video & filters.private & filters.user(ADMIN_ID))
async def admin_upload_video(client, message: Message):
    file_id = message.video.file_id
    add_video(file_id)
    await message.reply_text("✅ Video saved to storage!")

@app.on_callback_query(filters.regex("^admin_list_videos$"))
async def handle_list_videos(client, callback_query):
    videos = get_videos()
    if not videos:
        await callback_query.message.reply_text("⚠ No videos uploaded yet.")
        await callback_query.answer()
        return

    response = "🎬 Uploaded Videos:\n\n"
    for i, vid in enumerate(videos, start=1):
        response += f"{i}. `{vid}`\n"

    if len(response) > 4000:
        filename = "videos_list.txt"
        with open(filename, "w") as f:
            f.write(response)
        await client.send_document(callback_query.message.chat.id, filename, caption="🎬 Full video list")
        os.remove(filename)
    else:
        await callback_query.message.reply_text(response)
    await callback_query.answer()

@app.on_callback_query(filters.regex("^admin_delete_video$"))
async def handle_delete_video_start(client, callback_query):
    admin_action_state[callback_query.from_user.id] = "delete_video"
    await callback_query.message.reply_text("🗑 Send me the video file_id to delete.")
    await callback_query.answer()

@app.on_message(filters.private & filters.user(ADMIN_ID))
async def handle_admin_input(client, message):
    if message.from_user.id not in admin_action_state:
        return
    action = admin_action_state.pop(message.from_user.id)

    if action in ["admin_add_points", "admin_remove_points"]:
        try:
            uid, points = map(int, message.text.split())
            user = get_user(uid)
            new_points = user["points"] + points if action == "admin_add_points" else max(0, user["points"] - points)
            update_user(uid, points=new_points)
            await message.reply_text(f"✅ Updated user {uid} points: {new_points}")
        except:
            await message.reply_text("⚠ Invalid format. Use: `user_id points`")

    elif action == "admin_broadcast":
        text = message.text
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT user_id FROM users")
        users = [row[0] for row in c.fetchall()]
        conn.close()
        success = 0
        for uid in users:
            try:
                await client.send_message(uid, text)
                success += 1
                await asyncio.sleep(0.1)
            except:
                continue
        await message.reply_text(f"📢 Broadcast sent to {success} users.")

    elif action == "delete_video":
        vid = message.text.strip()
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM videos WHERE file_id=?", (vid,))
        conn.commit()
        conn.close()
        await message.reply_text("✅ Video deleted successfully!")

# ================== RUN ==================
print("🚀 Anime Bot fully started with all features!")
app.run()