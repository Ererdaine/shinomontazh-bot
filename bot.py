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

# Состояния для диалога добавления клиента
NAME, PHONE, CAR, TIRES = range(4)

# --- Инициализация базы данных ---
async def init_db(app):
    async with aiosqlite.connect("shinomontazh.db") as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                phone TEXT UNIQUE,
                car TEXT,
                tires TEXT
            )
        """)
        await db.commit()

# --- Главное меню ---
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

# --- Добавление клиента ---
async def add_client_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Введи имя клиента (или напиши 'Камри Сергей', если имени нет):",
        reply_markup=ReplyKeyboardRemove(),
    )
    return NAME

async def add_client_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['name'] = update.message.text
    await update.message.reply_text("Отлично. Теперь введи номер телефона:")
    return PHONE

async def add_client_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['phone'] = update.message.text
    await update.message.reply_text("Какой у него автомобиль? (Например: Камри, А123БВ):")
    return CAR

async def add_client_car(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['car'] = update.message.text
    await update.message.reply_text("Что по шинам? (Например: Зима 205/55 R16, сдал на хранение):")
    return TIRES

async def add_client_tires(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['tires'] = update.message.text
    
    # Сохраняем в базу
    try:
        async with aiosqlite.connect("shinomontazh.db") as db:
            await db.execute(
                "INSERT INTO clients (name, phone, car, tires) VALUES (?, ?, ?, ?)",
                (context.user_data['name'], context.user_data['phone'], context.user_data['car'], context.user_data['tires'])
            )
            await db.commit()
        await update.message.reply_text(f"✅ Клиент {context.user_data['name']} добавлен!")
    except aiosqlite.IntegrityError:
        await update.message.reply_text("⚠️ Клиент с таким номером телефона уже есть в базе.")
        
    await start(update, context)
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Отменено.", reply_markup=ReplyKeyboardMarkup([["🔍 Найти клиента", "➕ Добавить клиента"], ["📋 Записи на сегодня", "🛞 Хранение шин"]], resize_keyboard=True))
    return ConversationHandler.END

# --- Поиск клиента ---
async def find_client(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = update.message.text
    
    async with aiosqlite.connect("shinomontazh.db") as db:
        async with db.execute("SELECT name, phone, car, tires FROM clients WHERE phone LIKE ?", (f"%{phone}%",)) as cursor:
            row = await cursor.fetchone()
            
    if row:
        name, phone_db, car, tires = row
        text = f"👤 **Имя:** {name}\n📞 **Телефон:** {phone_db}\n🚗 **Авто:** {car}\n🛞 **Шины:** {tires}"
        await update.message.reply_text(text, parse_mode="Markdown")
    else:
        await update.message.reply_text("Клиент не найден. Проверь номер или добавь нового.")
    
    await start(update, context)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Скоро добавим записи и хранение.")

def main():
    # Создаем приложение и передаем функцию init_db в post_init
    app = Application.builder().token(TOKEN).post_init(init_db).build()
    
    # Обработчик диалога добавления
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
    
    # Добавляем хэндлеры
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(conv_handler)
    
    # Перехватываем всё остальное (для поиска)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & ~filters.Regex("^🔍 Найти клиента$"), find_client))
    app.add_handler(MessageHandler(filters.Regex("^🔍 Найти клиента$"), lambda u, c: u.message.reply_text("Просто отправь мне номер телефона клиента, и я его найду.")))

    print("Бот запущен...")
    app.run_polling()

if __name__ == "__main__":
    main()
