import os
import json
import asyncio
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler, filters,
    CallbackQueryHandler, ContextTypes, ConversationHandler
)
from telethon.sync import TelegramClient
from telethon.sessions import StringSession
from telethon.errors.rpcerrorlist import SessionPasswordNeededError, FloodWaitError
from telethon.tl.functions.channels import JoinChannelRequest

# Konfiguratsiya
API_ID = 21271835
API_HASH = "fb62b9be23ed8bb63270d1dc37e95ba4"
BOT_TOKEN = "8300875932:AAG_K8OE-CvtjEVOhnieG0ioAaIZSoS2oAI"
ADMIN_USERNAME = "@wwwwertyiu"  # Admin username

# Majburiy obuna
REQUIRED_CHANNEL = "@starsolishuchuntest"  # Majburiy obuna kanali
CHANNEL_ID = -1001234567890  # Kanal ID (real ID bilan almashtiring)

# Fayllar va papkalar
SESSION_DIR = "sessions12"
DATA_DIR = "data"
COMPANIES_FILE = os.path.join(DATA_DIR, "companies.json")
USERS_FILE = os.path.join(DATA_DIR, "users.json")

# Papkalarni yaratish
for directory in [SESSION_DIR, DATA_DIR]:
    if not os.path.exists(directory):
        os.makedirs(directory)

# Bosqichlar
PHONE, CODE, PASSWORD, COMPANY_NAME, COMPANY_GROUP, COMPANY_MSG, COMPANY_INTERVAL, COMPANY_CONFIRM = range(8)
ADMIN_BROADCAST = 100

# Ma'lumotlar saqlash
session_data = {}
company_data = {}
user_companies = {}
active_companies = {}
all_users = set()

# --- Ma'lumotlarni yuklash va saqlash ---
def load_data():
    global user_companies, all_users
    try:
        if os.path.exists(COMPANIES_FILE):
            with open(COMPANIES_FILE, 'r', encoding='utf-8') as f:
                user_companies = json.load(f)
        if os.path.exists(USERS_FILE):
            with open(USERS_FILE, 'r', encoding='utf-8') as f:
                all_users = set(json.load(f))
    except Exception as e:
        print(f"Ma'lumotlarni yuklashda xatolik: {e}")

def save_data():
    try:
        # Kompaniyalarni saqlash (faqat ma'lumotlar, tasklar emas)
        companies_to_save = {}
        for user_id, companies in user_companies.items():
            companies_to_save[user_id] = {}
            for comp_name, comp_data in companies.items():
                companies_to_save[user_id][comp_name] = {
                    "name": comp_data.get("name", comp_name),
                    "group": comp_data.get("group", ""),
                    "message_text": comp_data.get("message_text", ""),
                    "message_photo": comp_data.get("message_photo", ""),
                    "interval": comp_data.get("interval", 5),
                    "created_at": comp_data.get("created_at", datetime.now().isoformat()),
                    "status": comp_data.get("status", "stopped")
                }
        
        with open(COMPANIES_FILE, 'w', encoding='utf-8') as f:
            json.dump(companies_to_save, f, ensure_ascii=False, indent=2)
        
        # Foydalanuvchilarni saqlash
        with open(USERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(all_users), f)
    except Exception as e:
        print(f"Ma'lumotlarni saqlashda xatolik: {e}")

# --- Majburiy obuna tekshirish ---
async def check_subscription(user_id, context):
    """Foydalanuvchi obuna bo'lganligini tekshiradi"""
    try:
        member = await context.bot.get_chat_member(REQUIRED_CHANNEL, user_id)
        return member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        print(f"Obuna tekshirishda xatolik: {e}")
        return False

def get_subscription_keyboard():
    """Obuna tugmalari"""
    keyboard = [
        [InlineKeyboardButton("📢 Kanalga obuna bo'lish", url=f"https://t.me/{REQUIRED_CHANNEL[1:]}")],
        [InlineKeyboardButton("✅ Obunani tekshirish", callback_data="check_subscription")]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_subscription_message():
    """Obuna xabari"""
    subscription_text = f"""🔒 Botdan foydalanish uchun kanalimizga obuna bo'ling!

📢 Kanal: {REQUIRED_CHANNEL}

🎯 Kanalimizda:
• Yangi funksiyalar haqida xabar
• Foydali maslahatlar
• Bot yangilanishlari
• Texnik yordam

👇 Avval obuna bo'ling, keyin "✅ Obunani tekshirish" tugmasini bosing"""
    return subscription_text

# --- Admin tekshirish ---
def is_admin(user):
    return user.username == ADMIN_USERNAME

# --- Yordamchi funksiyalar ---
def get_welcome_message(name):
    welcome_text = f"""Salom <b>{name}</b>! 👋

👇 Quyidagilardan birini tanlang:
"""
    return welcome_text

def get_main_menu(is_admin_user=False):
    keyboard = [
        [InlineKeyboardButton("📱 Hissobraqam qo'shish", callback_data="create_session")],
        [InlineKeyboardButton("🏢 Avtoxabarchi yaratish", callback_data="create_company")],
        [InlineKeyboardButton("📂 Mening xabarchlarim", callback_data="my_companies")],
        [InlineKeyboardButton("📂 Mening hissobraqamlarim", callback_data="my_sessions")]
    ]
    
    if is_admin_user:
        keyboard.append([InlineKeyboardButton("🔧 Admin Panel", callback_data="admin_panel")])
    
    return InlineKeyboardMarkup(keyboard)

def get_admin_menu():
    keyboard = [
        [InlineKeyboardButton("👥 Foydalanuvchilar soni", callback_data="admin_users")],
        [InlineKeyboardButton("📊 Sessiyalar soni", callback_data="admin_sessions")],
        [InlineKeyboardButton("🏢 Hammaga xabar yuborish", callback_data="admin_broadcast")],
        [InlineKeyboardButton("📝 Welcome message tahrirlash", callback_data="admin_welcome")],
        [InlineKeyboardButton("🚫 Foydalanuvchini ban qilish", callback_data="admin_ban")],
        [InlineKeyboardButton("✅ Foydalanuvchini unban qilish", callback_data="admin_unban")],
        [InlineKeyboardButton("🔙 Orqaga", callback_data="back_to_main")]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_company_control_menu(company_name, status):
    keyboard = []
    if status == "running":
        keyboard.append([InlineKeyboardButton("⏸️ To'xtatish", callback_data=f"pause_{company_name}")])
    else:
        keyboard.append([InlineKeyboardButton("▶️ Ishga tushirish", callback_data=f"start_{company_name}")])
    
    keyboard.extend([
        [InlineKeyboardButton("🗑️ O'chirish", callback_data=f"delete_{company_name}")],
        [InlineKeyboardButton("📊 Statistika", callback_data=f"stats_{company_name}")],
        [InlineKeyboardButton("🔙 Orqaga", callback_data="my_companies")]
    ])
    return InlineKeyboardMarkup(keyboard)

def clean_code(code_str):
    return code_str.replace(".", "").strip()

# --- Ma'lumotlarni yuklash ---
load_data()

# --- Bot boshlanishi ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = str(user.id)
    all_users.add(user_id)
    save_data()
    
    # Admin uchun obuna majburiy emas
    if not is_admin(user):
        # Obunani tekshirish
        is_subscribed = await check_subscription(int(user_id), context)
        if not is_subscribed:
            await update.message.reply_text(
                get_subscription_message(),
                reply_markup=get_subscription_keyboard()
            )
            return ConversationHandler.END
    
    admin_status = is_admin(user)
    await update.message.reply_text(
        get_welcome_message(user.full_name), 
        reply_markup=get_main_menu(admin_status),
        parse_mode='HTML'
    )

# --- Inline tugmalarni boshqarish ---
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = update.effective_user
    user_id = str(user.id)

    # Obunani tekshirish tugmasi
    if query.data == "check_subscription":
        if not is_admin(user):
            is_subscribed = await check_subscription(int(user_id), context)
            if not is_subscribed:
                error_message = "❌ Siz hali kanalga obuna bo'lmagan ekan!\n\n" + get_subscription_message()
                await query.message.edit_text(
                    error_message,
                    reply_markup=get_subscription_keyboard()
                )
                return ConversationHandler.END
        
        # Obuna tasdiqlandi
        admin_status = is_admin(user)
        success_message = f"✅ Obuna tasdiqlandi!\n\n{get_welcome_message(user.full_name)}"
        await query.message.edit_text(
            success_message,
            reply_markup=get_main_menu(admin_status),
            parse_mode='HTML'
        )
        return ConversationHandler.END

    # Admin bo'lmagan foydalanuvchilar uchun obuna tekshirish
    if not is_admin(user):
        is_subscribed = await check_subscription(int(user_id), context)
        if not is_subscribed:
            await query.message.edit_text(
                get_subscription_message(),
                reply_markup=get_subscription_keyboard()
            )
            return ConversationHandler.END

    if query.data == "create_session":
        instruction_text = """📱 <b>Telefon raqamingizni kiriting</b>

<b>Format:</b> +998901234567

⚠️ <b>Muhim:</b>
• + belgisi bilan boshlang
• Bo'sh joy va tire (-) qo'ymang
• Faqat raqamlar

<b>Misol:</b>
✅ +998901234567
❌ +998 90 123 45 67
❌ 998901234567"""
        await query.message.reply_text(instruction_text, parse_mode='HTML')
        return PHONE

    elif query.data == "my_sessions":
        files = [f for f in os.listdir(SESSION_DIR) if f.startswith(user_id)]
        if files:
            msg = "📂 Mavjud sessiyalar:\n" + "\n".join(f"✅ {f}" for f in files)
        else:
            msg = "⛔ Sessiyalar topilmadi."
        await query.message.reply_text(msg)
        return ConversationHandler.END

    elif query.data == "create_company":
        await query.message.reply_text("🏢 Kompaniya nomini kiriting:")
        return COMPANY_NAME

    elif query.data == "my_companies":
        companies = user_companies.get(user_id, {})
        if companies:
            text = "🏢 Sizning kompaniyalaringiz:\n\n"
            keyboard = []
            for comp_name, comp in companies.items():
                status = comp.get("status", "stopped")
                status_emoji = "🟢" if status == "running" else "🔴"
                text += f"{status_emoji} <b>{comp_name}</b>\n"
                text += f"   └ Guruh: {comp.get('group', 'N/A')}\n"
                interval_value = comp.get('interval', 'N/A')
                text += f"   └ Interval: {interval_value} daqiqa\n\n"
                
                keyboard.append([InlineKeyboardButton(
                    f"{status_emoji} {comp_name}", 
                    callback_data=f"manage_{comp_name}"
                )])
            
            keyboard.append([InlineKeyboardButton("🔙 Orqaga", callback_data="back_to_main")])
            await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='HTML')
        else:
            await query.message.edit_text("⛔ Sizda hali kompaniya yo'q.")
        return ConversationHandler.END

    elif query.data.startswith("manage_"):
        comp_name = query.data[7:]
        companies = user_companies.get(user_id, {})
        comp = companies.get(comp_name)
        if comp:
            status = comp.get("status", "stopped")
            status_text = "🟢 Faol" if status == "running" else "🔴 To'xtatilgan"
            text = f"🏢 <b>{comp_name}</b> boshqaruvi\n\n"
            text += f"📊 Status: {status_text}\n"
            text += f"🔗 Guruh: {comp.get('group', 'N/A')}\n"
            interval_value = comp.get('interval', 'N/A')
            text += f"⏱️ Interval: {interval_value} daqiqa\n"
            created_date = comp.get('created_at', 'N/A')[:10]
            text += f"📅 Yaratilgan: {created_date}\n"
            
            await query.message.edit_text(
                text, 
                reply_markup=get_company_control_menu(comp_name, status),
                parse_mode='HTML'
            )

    elif query.data.startswith("start_"):
        comp_name = query.data[6:]
        await start_company_by_name(user_id, comp_name, query.message)

    elif query.data.startswith("pause_"):
        comp_name = query.data[6:]
        await pause_company_by_name(user_id, comp_name, query.message)

    elif query.data.startswith("delete_"):
        comp_name = query.data[7:]
        await delete_company_by_name(user_id, comp_name, query.message)

    elif query.data.startswith("stats_"):
        comp_name = query.data[6:]
        await show_company_stats(user_id, comp_name, query.message)

    # Admin paneli
    elif query.data == "admin_panel" and is_admin(user):
        await query.message.edit_text("🔧 <b>Admin Panel</b>", reply_markup=get_admin_menu(), parse_mode='HTML')

    elif query.data == "admin_users" and is_admin(user):
        users_count = len(all_users)
        admin_users_text = f"👥 Jami foydalanuvchilar: <b>{users_count}</b>"
        await query.message.edit_text(admin_users_text, reply_markup=get_admin_menu(), parse_mode='HTML')

    elif query.data == "admin_sessions" and is_admin(user):
        session_files = [f for f in os.listdir(SESSION_DIR) if f.endswith('.txt')]
        sessions_count = len(session_files)
        admin_sessions_text = f"📊 Jami sessiyalar: <b>{sessions_count}</b>"
        await query.message.edit_text(admin_sessions_text, reply_markup=get_admin_menu(), parse_mode='HTML')

    elif query.data == "admin_broadcast" and is_admin(user):
        await query.message.reply_text("📢 Hammaga yubormoqchi bo'lgan xabaringizni yozing:")
        return ADMIN_BROADCAST

    elif query.data == "back_to_main":
        admin_status = is_admin(user)
        await query.message.edit_text(
            get_welcome_message(user.full_name),
            reply_markup=get_main_menu(admin_status),
            parse_mode='HTML'
        )

    return ConversationHandler.END

# --- Kompaniya boshqaruvi ---
async def start_company_by_name(user_id, company_name, message):
    companies = user_companies.get(user_id, {})
    comp = companies.get(company_name)
    
    if not comp:
        await message.edit_text("❌ Kompaniya topilmadi.")
        return

    # Sessiya faylini tekshirish
    session_file = os.path.join(SESSION_DIR, f"{user_id}_session.txt")
    if not os.path.exists(session_file):
        await message.edit_text("❌ Sessiya topilmadi, avval sessiya yarating.")
        return

    try:
        with open(session_file, "r") as f:
            string_session = f.read().strip()

        client = TelegramClient(StringSession(string_session), API_ID, API_HASH)
        await client.connect()
        
        # Clientni avtorizatsiya qilish
        if not await client.is_user_authorized():
            await message.edit_text("❌ Sessiya yaroqsiz. Iltimos, qaytadan sessiya yarating.")
            await client.disconnect()
            return
        
        # Me ma'lumotini olish (debug uchun)
        me = await client.get_me()
        print(f"✅ Akkaunt: {me.first_name} (@{me.username if me.username else 'username yo\'q'})")
        
        # Guruhga qo'shilishni tekshirish
        try:
            group_entity = await client.get_entity(comp["group"])
            group_name = group_entity.title if hasattr(group_entity, 'title') else comp['group']
            print(f"✅ Guruh topildi: {group_name}")
            
            # Guruhga a'zolikni tekshirish
            try:
                participant = await client.get_permissions(group_entity, 'me')
                if participant.is_banned:
                    await message.edit_text(f"❌ Siz {group_name} guruhida banlangansiz!")
                    await client.disconnect()
                    return
                print(f"✅ Guruhda a'zolik tasdiqlandi")
            except Exception as perm_error:
                print(f"⚠️ A'zolik tekshiruvida xatolik: {perm_error}")
                
        except Exception as e:
            error_msg = str(e)
            print(f"❌ Guruh xatoligi: {error_msg}")
            await message.edit_text(f"❌ Guruhga kirish imkoni yo'q: {error_msg}\n\nIltimos:\n• Guruh manzilini tekshiring\n• Akkauntingiz guruhga qo'shilganligini tasdiqlang\n• Guruh username to'g'ri ekanligini tekshiring")
            await client.disconnect()
            return

        # Xabar yuborish vazifasini yaratish
        async def send_messages():
            message_count = 0
            while True:
                try:
                    message_photo = comp.get("message_photo")
                    message_text = comp.get("message_text", "")
                    interval_minutes = comp.get("interval", 5)
                    
                    message_count += 1
                    print(f"[{datetime.now()}] {company_name}: Xabar #{message_count} yuborilmoqda...")
                    
                    # Xabar yuborish
                    if message_photo and os.path.exists(message_photo):
                        sent_msg = await client.send_file(
                            comp["group"], 
                            message_photo, 
                            caption=message_text
                        )
                        print(f"[{datetime.now()}] {company_name}: ✅ Rasm yuborildi (ID: {sent_msg.id})")
                    else:
                        if not message_text:
                            message_text = "Test xabar"
                        sent_msg = await client.send_message(comp["group"], message_text)
                        print(f"[{datetime.now()}] {company_name}: ✅ Matn yuborildi (ID: {sent_msg.id})")
                    
                    # Keyingi xabar uchun kutish
                    print(f"[{datetime.now()}] {company_name}: ⏳ Keyingi xabar {interval_minutes} daqiqadan keyin yuboriladi")
                    await asyncio.sleep(interval_minutes * 60)
                    
                except FloodWaitError as e:
                    print(f"[{datetime.now()}] {company_name}: ⚠️ FloodWait - {e.seconds} soniya kutish kerak")
                    await asyncio.sleep(e.seconds)
                except Exception as e:
                    print(f"[{datetime.now()}] {company_name}: ❌ Xatolik - {str(e)}")
                    import traceback
                    traceback.print_exc()
                    # Xatolik bo'lsa ham davom etish
                    interval_minutes = comp.get("interval", 5)
                    print(f"[{datetime.now()}] {company_name}: 🔄 {interval_minutes} daqiqadan keyin qayta uriniladi")
                    await asyncio.sleep(interval_minutes * 60)

        task = asyncio.create_task(send_messages())
        
        # Faol kompaniyalar ro'yxatiga qo'shish
        active_companies[f"{user_id}_{company_name}"] = {
            "task": task,
            "client": client,
            "user_id": user_id,
            "company_name": company_name
        }

        # Statusni yangilash
        comp["status"] = "running"
        save_data()

        interval_value = comp.get('interval', 5)
        success_text = f"✅ {company_name} ishga tushirildi!\n\n📤 Birinchi xabar hozir yuborilmoqda...\n⏱️ Keyingi xabarlar har {interval_value} daqiqada yuboriladi."
        await message.edit_text(
            success_text,
            reply_markup=get_company_control_menu(company_name, "running")
        )

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Start company xatolik: {error_details}")
        error_text = f"❌ Xatolik: {str(e)}\n\nIltimos, sessiya va guruh manzilini tekshiring."
        await message.edit_text(error_text)

async def pause_company_by_name(user_id, company_name, message):
    key = f"{user_id}_{company_name}"
    active_comp = active_companies.get(key)
    
    if active_comp:
        # Taskni to'xtatish
        active_comp["task"].cancel()
        
        # Clientni yopish
        try:
            await active_comp["client"].disconnect()
        except:
            pass
        
        # Faol ro'yxatdan o'chirish
        del active_companies[key]
        
        # Statusni yangilash
        companies = user_companies.get(user_id, {})
        if company_name in companies:
            companies[company_name]["status"] = "stopped"
            save_data()

        pause_text = f"⏸️ <b>{company_name}</b> to'xtatildi."
        await message.edit_text(
            pause_text,
            reply_markup=get_company_control_menu(company_name, "stopped"),
            parse_mode='HTML'
        )
    else:
        await message.edit_text("❌ Kompaniya faol emas.")

async def delete_company_by_name(user_id, company_name, message):
    # Avval to'xtatish
    await pause_company_by_name(user_id, company_name, message)
    
    # Ma'lumotlar bazasidan o'chirish
    companies = user_companies.get(user_id, {})
    if company_name in companies:
        del companies[company_name]
        save_data()
        
        delete_text = f"🗑️ <b>{company_name}</b> o'chirildi."
        await message.edit_text(delete_text, parse_mode='HTML')
    else:
        await message.edit_text("❌ Kompaniya topilmadi.")

async def show_company_stats(user_id, company_name, message):
    companies = user_companies.get(user_id, {})
    comp = companies.get(company_name)
    
    if comp:
        text = f"📊 <b>{company_name}</b> statistikasi\n\n"
        created_date = comp.get('created_at', 'N/A')[:19]
        text += f"📅 Yaratilgan: {created_date}\n"
        status_text = "🟢 Faol" if comp.get('status') == 'running' else "🔴 To'xtatilgan"
        text += f"📊 Status: {status_text}\n"
        text += f"🔗 Guruh: {comp.get('group', 'N/A')}\n"
        interval_value = comp.get('interval', 'N/A')
        text += f"⏱️ Interval: {interval_value} daqiqa\n"
        message_length = len(comp.get('message_text', ''))
        text += f"📝 Xabar uzunligi: {message_length} belgi\n"
        has_photo = "Bor" if comp.get('message_photo') else "Yo'q"
        text += f"🖼️ Rasm: {has_photo}\n"
        
        await message.edit_text(
            text,
            reply_markup=get_company_control_menu(company_name, comp.get("status", "stopped")),
            parse_mode='HTML'
        )

# --- Admin broadcast ---
async def admin_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user):
        return ConversationHandler.END
    
    message_text = update.message.text
    sent_count = 0
    failed_count = 0
    
    status_message = await update.message.reply_text("📤 Xabar yuborilmoqda...")
    
    for user_id in all_users:
        try:
            broadcast_text = f"📢 <b>Admin xabari:</b>\n\n{message_text}"
            await context.bot.send_message(chat_id=int(user_id), text=broadcast_text, parse_mode='HTML')
            sent_count += 1
        except Exception as e:
            failed_count += 1
        
        # Har 10 ta xabardan keyin statusni yangilash
        if (sent_count + failed_count) % 10 == 0:
            progress_text = f"📤 Yuborildi: {sent_count}, Xato: {failed_count}"
            await status_message.edit_text(progress_text)
    
    final_text = f"✅ Xabar yuborish tugadi!\n\n📊 Yuborildi: {sent_count}\n❌ Xato: {failed_count}"
    await status_message.edit_text(final_text)
    return ConversationHandler.END

# --- Sessiya yaratish uchun telefon ---
async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = str(user.id)
    
    # Obunani tekshirish
    if not is_admin(user):
        is_subscribed = await check_subscription(int(user_id), context)
        if not is_subscribed:
            await update.message.reply_text(
                get_subscription_message(),
                reply_markup=get_subscription_keyboard()
            )
            return ConversationHandler.END
    
    phone = update.message.text.strip().replace(" ", "").replace("-", "")
    print(f"📱 Telefon raqam qabul qilindi: {phone}")
    
    # Telefon raqam formatini tekshirish
    if not phone.startswith("+"):
        await update.message.reply_text("❌ Telefon raqam + belgisi bilan boshlanishi kerak!\n\nMasalan: +998901234567")
        return PHONE
    
    if len(phone) < 10 or len(phone) > 16:
        await update.message.reply_text("❌ Telefon raqam uzunligi noto'g'ri!\n\nMasalan: +998901234567")
        return PHONE
    
    session_data[user_id] = {"phone": phone}

    client = TelegramClient(StringSession(), API_ID, API_HASH)
    await client.connect()
    print(f"🔌 Telegram serveriga ulandi")
    try:
        await client.send_code_request(phone)
        print(f"✅ Kod yuborildi: {phone}")
        session_data[user_id]["client"] = client
        
        code_instruction = """✅ <b>Kod yuborildi!</b>

📱 Telegram'dan kelgan kodni kiriting.

<b>Format:</b> Faqat raqamlar
<b>Misol:</b> 12345

⚠️ Kod 5 daqiqa amal qiladi."""
        await update.message.reply_text(code_instruction, parse_mode='HTML')
        return CODE
    except FloodWaitError as e:
        print(f"⚠️ FloodWait: {e.seconds} soniya")
        hours = e.seconds // 3600
        minutes = (e.seconds % 3600) // 60
        error_text = f"⚠️ <b>Telegram cheklovi!</b>\n\n"
        error_text += f"Bu telefon raqam bilan {hours} soat {minutes} daqiqa kutish kerak.\n\n"
        error_text += f"<b>Yechim:</b>\n"
        error_text += f"• Boshqa telefon raqam ishlatib ko'ring\n"
        error_text += f"• Yoki {hours} soatdan keyin qaytadan urinib ko'ring"
        await update.message.reply_text(error_text, parse_mode='HTML')
        await client.disconnect()
        return ConversationHandler.END
    except Exception as e:
        print(f"❌ Kod yuborishda xatolik: {e}")
        import traceback
        traceback.print_exc()
        error_text = f"❌ Xatolik: {str(e)}\n\nIltimos, telefon raqamni tekshiring va qaytadan urinib ko'ring."
        await update.message.reply_text(error_text)
        await client.disconnect()
        return ConversationHandler.END

# --- Kodni olish ---
async def get_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    code_raw = update.message.text.strip()
    code = clean_code(code_raw)
    print(f"🔢 Kod qabul qilindi: {code}")
    data = session_data.get(user_id)
    
    if not data:
        await update.message.reply_text("❌ Sessiya ma'lumotlari topilmadi. Qaytadan /start bosing.")
        return ConversationHandler.END
    
    client = data.get("client")
    if not client:
        await update.message.reply_text("❌ Client topilmadi. Qaytadan /start bosing.")
        return ConversationHandler.END

    try:
        print(f"🔐 Sign in qilinmoqda...")
        await client.sign_in(data["phone"], code)
        string_session = client.session.save()
        file_path = os.path.join(SESSION_DIR, f"{user_id}_session.txt")
        with open(file_path, "w") as f:
            f.write(string_session)
        print(f"✅ Sessiya saqlandi: {file_path}")

        # Akkaunt ma'lumotini olish
        me = await client.get_me()
        success_msg = f"✅ Sessiya yaratildi va saqlandi!\n\n👤 Akkaunt: {me.first_name}"
        if me.username:
            success_msg += f" (@{me.username})"
        await update.message.reply_text(success_msg)
        await client.disconnect()
        return ConversationHandler.END

    except SessionPasswordNeededError:
        print(f"🔐 2FA talab qilinmoqda")
        await update.message.reply_text("🔐 Iltimos, 2-bosqichli parolni kiriting:")
        return PASSWORD

    except Exception as e:
        print(f"❌ Kod xatosi: {e}")
        import traceback
        traceback.print_exc()
        await update.message.reply_text(f"❌ Kod xato: {str(e)}\n\nQaytadan urinib ko'ring")
        return CODE

# --- 2-bosqichli parolni olish ---
async def get_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    password = update.message.text.strip()
    print(f"🔐 2FA parol qabul qilindi")
    data = session_data.get(user_id)
    
    if not data:
        await update.message.reply_text("❌ Sessiya ma'lumotlari topilmadi. Qaytadan /start bosing.")
        return ConversationHandler.END
    
    client = data.get("client")
    if not client:
        await update.message.reply_text("❌ Client topilmadi. Qaytadan /start bosing.")
        return ConversationHandler.END

    try:
        print(f"🔐 2FA bilan sign in qilinmoqda...")
        await client.sign_in(password=password)
        string_session = client.session.save()
        file_path = os.path.join(SESSION_DIR, f"{user_id}_session.txt")
        with open(file_path, "w") as f:
            f.write(string_session)
        print(f"✅ Sessiya saqlandi: {file_path}")

        # Akkaunt ma'lumotini olish
        me = await client.get_me()
        success_msg = f"✅ Sessiya yaratildi va saqlandi!\n\n👤 Akkaunt: {me.first_name}"
        if me.username:
            success_msg += f" (@{me.username})"
        await update.message.reply_text(success_msg)
    except Exception as e:
        print(f"❌ 2FA xatosi: {e}")
        import traceback
        traceback.print_exc()
        error_text = f"❌ Parol noto'g'ri: {e}"
        await update.message.reply_text(error_text)
    finally:
        await client.disconnect()
    return ConversationHandler.END

# --- Kompaniya yaratish ---
async def get_company_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = str(user.id)
    
    # Obunani tekshirish
    if not is_admin(user):
        is_subscribed = await check_subscription(int(user_id), context)
        if not is_subscribed:
            await update.message.reply_text(
                get_subscription_message(),
                reply_markup=get_subscription_keyboard()
            )
            return ConversationHandler.END

    company_name = update.message.text.strip()
    
    # Kompaniya nomini tekshirish
    if user_id in user_companies and company_name in user_companies[user_id]:
        await update.message.reply_text("❌ Bu nom bilan kompaniya allaqachon mavjud. Boshqa nom tanlang:")
        return COMPANY_NAME
    
    company_data[user_id] = {"name": company_name}
    await update.message.reply_text("📝 Guruh/kanal manzilini kiriting (masalan: @mygroup yoki https://t.me/mygroup):")
    return COMPANY_GROUP

async def get_company_group(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    group = update.message.text.strip()
    
    company_data[user_id]["group"] = group
    await update.message.reply_text("📝 Yubormoqchi bo'lgan xabaringizni kiriting (matn yoki rasm bilan):")
    return COMPANY_MSG

async def get_company_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    message = update.message
    
    # Matn xabari
    if message.text:
        company_data[user_id]["message_text"] = message.text
        company_data[user_id]["message_photo"] = None
    
    # Rasm bilan xabar
    elif message.photo:
        # Eng yuqori sifatli rasmni olish
        photo = message.photo[-1]
        file = await context.bot.get_file(photo.file_id)
        
        # Rasm faylini saqlash
        photo_dir = os.path.join(DATA_DIR, "photos")
        if not os.path.exists(photo_dir):
            os.makedirs(photo_dir)
        
        photo_path = os.path.join(photo_dir, f"{user_id}_{photo.file_id}.jpg")
        await file.download_to_drive(photo_path)
        
        company_data[user_id]["message_photo"] = photo_path
        company_data[user_id]["message_text"] = message.caption or ""
    
    else:
        await update.message.reply_text("❌ Faqat matn yoki rasm yuboring. Qaytadan urinib ko'ring:")
        return COMPANY_MSG
    
    await update.message.reply_text("⏱️ Xabarlar orasidagi interval (daqiqada) kiriting (masalan: 5):")
    return COMPANY_INTERVAL

async def get_company_interval(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    interval_text = update.message.text.strip()
    
    try:
        interval = int(interval_text)
        if interval < 1:
            await update.message.reply_text("❌ Interval kamida 1 daqiqa bo'lishi kerak:")
            return COMPANY_INTERVAL
        
        company_data[user_id]["interval"] = interval
        
        # Tasdiqlash xabari
        comp_data = company_data[user_id]
        confirmation_text = f"""✅ <b>Kompaniya ma'lumotlari:</b>

🏢 <b>Nom:</b> {comp_data['name']}
🔗 <b>Guruh:</b> {comp_data['group']}
📝 <b>Xabar:</b> {comp_data.get('message_text', 'Rasm bilan xabar')[:50]}...
⏱️ <b>Interval:</b> {interval} daqiqa

Barcha ma'lumotlar to'g'rimi?"""
        
        keyboard = [
            [InlineKeyboardButton("✅ Ha, saqlash", callback_data="save_company")],
            [InlineKeyboardButton("❌ Yo'q, qaytadan", callback_data="cancel_company")]
        ]
        
        await update.message.reply_text(
            confirmation_text, 
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='HTML'
        )
        return COMPANY_CONFIRM
        
    except ValueError:
        await update.message.reply_text("❌ Faqat raqam kiriting (masalan: 5):")
        return COMPANY_INTERVAL

async def handle_company_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = str(query.from_user.id)
    
    if query.data == "save_company":
        # Kompaniyani saqlash
        comp_data = company_data.get(user_id, {})
        if comp_data:
            if user_id not in user_companies:
                user_companies[user_id] = {}
            
            user_companies[user_id][comp_data["name"]] = {
                "name": comp_data["name"],
                "group": comp_data["group"],
                "message_text": comp_data.get("message_text", ""),
                "message_photo": comp_data.get("message_photo"),
                "interval": comp_data["interval"],
                "created_at": datetime.now().isoformat(),
                "status": "stopped"
            }
            
            save_data()
            
            # Vaqtinchalik ma'lumotlarni tozalash
            if user_id in company_data:
                del company_data[user_id]
            
            success_text = f"✅ {comp_data['name']} kompaniyasi muvaffaqiyatli yaratildi!"
            admin_status = is_admin(query.from_user)
            await query.message.edit_text(
                success_text,
                reply_markup=get_main_menu(admin_status)
            )
        else:
            await query.message.edit_text("❌ Xatolik yuz berdi.")
    
    elif query.data == "cancel_company":
        # Kompaniya yaratishni bekor qilish
        if user_id in company_data:
            del company_data[user_id]
        
        admin_status = is_admin(query.from_user)
        await query.message.edit_text(
            get_welcome_message(query.from_user.full_name),
            reply_markup=get_main_menu(admin_status)
        )
    
    return ConversationHandler.END

# --- Xabar handler ---
async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Agar foydalanuvchi conversation state da bo'lsa, handle qilmaydi
    pass

# --- Botni ishga tushirish ---
def main():
    application = ApplicationBuilder().token(BOT_TOKEN).build()
    
    # Conversation handler yaratish
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(button_handler, pattern="^(create_session|create_company)$")
        ],
        states={
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
            CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_code)],
            PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_password)],
            COMPANY_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_company_name)],
            COMPANY_GROUP: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_company_group)],
            COMPANY_MSG: [MessageHandler((filters.TEXT | filters.PHOTO) & ~filters.COMMAND, get_company_message)],
            COMPANY_INTERVAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_company_interval)],
            COMPANY_CONFIRM: [CallbackQueryHandler(handle_company_confirmation, pattern="^(save_company|cancel_company)$")],
            ADMIN_BROADCAST: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_broadcast)]
        },
        fallbacks=[
            CommandHandler("start", start),
            CallbackQueryHandler(button_handler)
        ],
        allow_reentry=True
    )
    
    # Handlerlarni qo'shish
    application.add_handler(conv_handler)
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    # Botni ishga tushirish
    print("Bot ishga tushdi...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()