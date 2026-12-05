import os
import logging
import aiosqlite
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
    ConversationHandler,
)

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ.get("BOT_TOKEN")
DB_PATH = os.environ.get("DB_PATH", "shinomontazh.db")

NAME, PHONE, CAR, TIRES = range(4)

async def init_db(app):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                phone TEXT UNIQUE,
                car TEXT,
                tires TEXT
            )
        """)
        async with db.execute("PRAGMA table_info(clients)") as cur:
            cols = [r[1] for r in await cur.fetchall()]
        if "created_at" not in cols:
            await db.execute("ALTER TABLE clients ADD COLUMN created_at TEXT")
            await db.execute("UPDATE clients SET created_at = datetime('now') WHERE created_at IS NULL")
        await db.commit()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        ["🔍 Найти клиента", "➕ Добавить клиента"],
        ["📋 Записи на сегодня", "🛞 Хранение шин"],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "Привет! Это база шиномонтажа.\nВыбери действие:",
        reply_markup=reply_markup,
    )

# --- Добавление ---
async def add_client_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Введи имя клиента:", reply_markup=ReplyKeyboardRemove())
    return NAME

async def add_client_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['name'] = update.message.text
    await update.message.reply_text("Теперь введи номер телефона:")
    return PHONE

async def add_client_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['phone'] = update.message.text
    await update.message.reply_text("Какой автомобиль? (Марка, номер):")
    return CAR

async def add_client_car(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['car'] = update.message.text
    await update.message.reply_text("Что по шинам? (Размер, сезон, хранение):")
    return TIRES

async def add_client_tires(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['tires'] = update.message.text
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO clients (name, phone, car, tires, created_at) VALUES (?, ?, ?, ?, datetime('now'))",
                (context.user_data['name'], context.user_data['phone'], context.user_data['car'], context.user_data['tires'])
            )
            await db.commit()
        await update.message.reply_text(f"✅ Клиент {context.user_data['name']} добавлен!")
    except aiosqlite.IntegrityError:
        await update.message.reply_text("⚠️ Клиент с таким телефоном уже есть в базе.")
    
    await start(update, context)
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)
    return ConversationHandler.END

# --- Поиск (универсальный) ---
async def find_client(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text
    search_term = f"%{query}%"
    
    async with aiosqlite.connect(DB_PATH) as db:
        # Ищем по имени, телефону или машине
        async with db.execute(
            "SELECT name, phone, car, tires, created_at FROM clients WHERE name LIKE ? OR phone LIKE ? OR car LIKE ?", 
            (search_term, search_term, search_term)
        ) as cursor:
            rows = await cursor.fetchall()
            
    if rows:
        for row in rows:
            name, phone_db, car, tires, created = row
            text = f"👤 **Имя:** {name}\n📞 **Телефон:** {phone_db}\n🚗 **Авто:** {car}\n🛞 **Шины:** {tires}\n📅 **Добавлен:** {created}"
            await update.message.reply_text(text, parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ Ничего не найдено. Попробуй другое имя, номер или авто.")
    
    await start(update, context)

# --- Заглушки для кнопок ---
async def not_ready(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🛠️ Эта функция еще в разработке. Скоро добавим!")

def main(threaded=False):
    app = Application.builder().token(TOKEN).post_init(init_db).build()
    
    conv_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ Добавить клиента$"), add_client_start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_client_name)],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_client_phone)],
            CAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_client_car)],
            TIRES: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_client_tires)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    
    # Заглушки для двух кнопок
    app.add_handler(MessageHandler(filters.Regex("^📋 Записи на сегодня$"), not_ready))
    app.add_handler(MessageHandler(filters.Regex("^🛞 Хранение шин$"), not_ready))
    
    # Поиск по тексту (любой текст, кроме команд и кнопок)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & ~filters.Regex("^(🔍 Найти клиента|➕ Добавить клиента|📋 Записи на сегодня|🛞 Хранение шин)$"), find_client))
    
    # Подсказка для кнопки "Найти"
    app.add_handler(MessageHandler(filters.Regex("^🔍 Найти клиента$"), lambda u, c: u.message.reply_text("Просто отправь мне любое слово (имя, телефон или авто), и я найду клиента.")))

    print("Бот запущен...")
    app.run_polling(stop_signals=None) if threaded else app.run_polling()

if __name__ == "__main__":
    main()
