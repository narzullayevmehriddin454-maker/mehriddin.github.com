import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

TELEGRAM_BOT_TOKEN = "BU_YERGA_TELEGRAM_TOKENINGNI_QOY"
PAYMENT_PROVIDER_TOKEN = ""
ADVANCE_PAYMENT_PERCENT = 20

CAFE_INFO = (
    "🍽 *Tezkor Pizza*\n\n"
    "📍 Manzil: Toshkent, Chilonzor, 5-mavze\n"
    "🕐 Ish vaqti: 09:00 - 23:00 (har kuni)\n"
    "🚗 Yetkazib berish: 30-40 daqiqa (15,000 so'm)\n"
    "📞 Telefon: +998 90 123 45 67\n"
    "🪑 Sig'im: 40 o'rindiq, VIP zal mavjud"
)

MENU = {
    "pepperoni": {"name": "Pepperoni Pizza", "price": 45000},
    "margarita": {"name": "Margarita Pizza", "price": 38000},
    "hawaiian": {"name": "Hawaiian Pizza", "price": 50000},
    "lavash": {"name": "Lavash", "price": 22000},
    "cola": {"name": "Coca-Cola 0.5L", "price": 8000},
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

user_orders = {}


def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("ℹ️ Kafe haqida", callback_data="info")],
        [InlineKeyboardButton("📋 Menyu", callback_data="menu")],
        [InlineKeyboardButton("🪑 Joy band qilish", callback_data="book_start")],
    ])


def back_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Orqaga", callback_data="back_main")]])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Assalomu alaykum! 👋\nTezkor Pizza botiga xush kelibsiz.\nKerakli bo'limni tanlang:",
        reply_markup=main_menu_keyboard(),
    )


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "info":
        await query.edit_message_text(CAFE_INFO, parse_mode="Markdown", reply_markup=back_keyboard())

    elif data == "menu":
        text = "📋 *Menyu*\n\n"
        for item in MENU.values():
            text += f"• {item['name']} — {item['price']:,} so'm\n".replace(",", " ")
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

    elif data == "back_main":
        await query.edit_message_text("Kerakli bo'limni tanlang:", reply_markup=main_menu_keyboard())

    elif data == "book_start":
        user_orders[query.from_user.id] = {"items": {}}
        await show_item_selection(query)

    elif data.startswith("add_"):
        item_key = data.replace("add_", "")
        uid = query.from_user.id
        order = user_orders.setdefault(uid, {"items": {}})
        order["items"][item_key] = order["items"].get(item_key, 0) + 1
        await show_item_selection(query)

    elif data == "items_done":
        order = user_orders.get(query.from_user.id, {"items": {}})
        if not order["items"]:
            await query.answer("Avval kamida bitta taom tanlang!", show_alert=True)
            return
        await query.edit_message_text(
            "📅 Qaysi sanaga band qilmoqchisiz?\n\nSanani shu formatda yozing: KK.OO (masalan: 25.06)",
        )
        context.user_data["state"] = "waiting_date"

    elif data == "confirm_booking":
        await send_payment_or_request(query, context)


async def show_item_selection(query):
    uid = query.from_user.id
    order = user_orders.setdefault(uid, {"items": {}})
    text = "🍽 Taomlarni tanlang (bosgan sayin qo'shiladi):\n\n"
    buttons = []
    for key, item in MENU.items():
        count = order["items"].get(key, 0)
        label = f"{item['name']} — {item['price']:,} so'm".replace(",", " ")
        if count:
            label += f" ✅x{count}"
        buttons.append([InlineKeyboardButton(label, callback_data=f"add_{key}")])
    buttons.append([InlineKeyboardButton("✅ Tayyor, davom etish", callback_data="items_done")])
    buttons.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="back_main")])

    total = sum(MENU[k]["price"] * c for k, c in order["items"].items())
    if total:
        text += f"\n💰 Jami: {total:,} so'm".replace(",", " ")

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = context.user_data.get("state")
    uid = update.effective_user.id
    text = update.message.text.strip()

    if state == "waiting_date":
        user_orders.setdefault(uid, {"items": {}})["date"] = text
        context.user_data["state"] = "waiting_time"
        await update.message.reply_text("🕐 Soat nechida? (masalan: 19:00)")

    elif state == "waiting_time":
        user_orders[uid]["time"] = text
        context.user_data["state"] = "waiting_guests"
        await update.message.reply_text("👥 Nechta kishi bo'lasiz?")

    elif state == "waiting_guests":
        user_orders[uid]["guests"] = text
        context.user_data["state"] = None
        await show_booking_summary(update, uid)

    else:
        await update.message.reply_text("Iltimos, menyudan foydalaning:", reply_markup=main_menu_keyboard())


async def show_booking_summary(update: Update, uid: int):
    order = user_orders[uid]
    total = sum(MENU[k]["price"] * c for k, c in order["items"].items())
    advance = round(total * ADVANCE_PAYMENT_PERCENT / 100)
    order["total"] = total
    order["advance"] = advance

    items_text = "\n".join(f"• {MENU[k]['name']} x{c}" for k, c in order["items"].items())

    text = (
        "📝 Buyurtma tafsilotlari\n\n"
        f"{items_text}\n\n"
        f"📅 Sana: {order['date']}\n"
        f"🕐 Vaqt: {order['time']}\n"
        f"👥 Mehmonlar soni: {order['guests']}\n\n"
        f"💰 Jami summa: {total:,} so'm\n"
        f"💳 Oldindan to'lov ({ADVANCE_PAYMENT_PERCENT}%): {advance:,} so'm\n\n"
        "Joyni band qilish uchun oldindan to'lovni amalga oshiring."
    ).replace(",", " ")

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"💳 {advance:,} so'm to'lash".replace(",", " "), callback_data="confirm_booking")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="back_main")],
    ])

    await update.message.reply_text(text, reply_markup=keyboard)


async def send_payment_or_request(query, context):
    uid = query.from_user.id
    order = user_orders.get(uid)
    if not order:
        await query.edit_message_text("Xatolik yuz berdi. Qaytadan boshlang.", reply_markup=main_menu_keyboard())
        return

    await query.edit_message_text(
        "✅ Buyurtmangiz qabul qilindi!\n\n"
        f"Joyni tasdiqlash uchun {order['advance']:,} so'm miqdorida to'lovni quyidagi karta raqamiga o'tkazing:\n"
        "8600 XXXX XXXX XXXX\n\n"
        "To'lov chekini shu botga screenshot qilib yuboring, "
        "operatorimiz tasdiqlagach joyingiz band qilinadi.\n\n"
        "📞 Savol bo'lsa: +998 90 123 45 67".replace(",", " "),
    )


def main():
    if TELEGRAM_BOT_TOKEN == "BU_YERGA_TELEGRAM_TOKENINGNI_QOY":
        print("XATOLIK: Avval TELEGRAM_BOT_TOKEN ni sozlash kerak!")
        return
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    print("Bot ishga tushdi! To'xtatish uchun Ctrl+C bosing.")
    app.run_polling()


if __name__ == "__main__":
    main()
