import os
import json
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from datetime import datetime
import asyncio
import logging

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Configuration
BOT_TOKEN = "8753424062:AAEjbSyTwlaNsv1AXhGN9w1OzeYI2zqvq6A"  # Replace with your bot token

# File to store user price alerts
ALERTS_FILE = "price_alerts.json"

# Initialize empty alerts structure
def init_alerts():
    return {}

# Load existing alerts with proper structure
def load_alerts():
    try:
        if os.path.exists(ALERTS_FILE):
            with open(ALERTS_FILE, 'r') as f:
                alerts = json.load(f)
                # Ensure the structure is correct
                if not isinstance(alerts, dict):
                    return init_alerts()
                return alerts
        return init_alerts()
    except Exception as e:
        logger.error(f"Error loading alerts: {e}")
        return init_alerts()

# Save alerts to file
def save_alerts(alerts):
    try:
        with open(ALERTS_FILE, 'w') as f:
            json.dump(alerts, f, indent=2)
    except Exception as e:
        logger.error(f"Error saving alerts: {e}")

# Get current BTC price from Binance
def get_btc_price():
    try:
        response = requests.get('https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT', timeout=10)
        data = response.json()
        return float(data['price'])
    except Exception as e:
        logger.error(f"Error fetching price: {e}")
        return None

# Price monitoring function
async def check_price_and_alert(app=None):
    try:
        current_price = get_btc_price()
        if not current_price:
            return
        
        alerts = load_alerts()
        if not alerts:
            return
            
        users_to_notify = []
        updated_alerts = alerts.copy()
        
        for user_id, user_alerts in alerts.items():
            if not isinstance(user_alerts, list):
                updated_alerts[user_id] = []
                continue
                
            for alert_index, alert in enumerate(user_alerts):
                if not isinstance(alert, dict):
                    continue
                    
                if alert.get('active', False):
                    target_price = alert.get('target_price')
                    direction = alert.get('direction')
                    
                    if target_price is None or direction is None:
                        continue
                    
                    # Check if price meets target
                    if (direction == 'above' and current_price >= target_price) or \
                       (direction == 'below' and current_price <= target_price):
                        users_to_notify.append((user_id, target_price, direction))
                        # Deactivate alert after triggering
                        updated_alerts[user_id][alert_index]['active'] = False
        
        # Send notifications
        for user_id, target_price, direction in users_to_notify:
            try:
                message = (
                    f"🚨 PRICE ALERT! 🚨\n\n"
                    f"BTC/USD is now ${current_price:,.2f}\n"
                    f"Target: ${target_price:,.2f} ({direction})\n"
                    f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                )
                if app:
                    await app.bot.send_message(chat_id=int(user_id), text=message)
                    logger.info(f"Alert sent to user {user_id}")
            except Exception as e:
                logger.error(f"Error sending notification to {user_id}: {e}")
        
        # Save updated alerts
        if users_to_notify:
            save_alerts(updated_alerts)
            
    except Exception as e:
        logger.error(f"Error in price monitoring: {e}")

# Background task runner
async def price_monitor(application):
    while True:
        await check_price_and_alert(application)
        await asyncio.sleep(30)  # Check every 30 seconds

# Start command
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_message = (
        "🤖 *BTC Price Alert Bot* 🤖\n\n"
        "I'll notify you when BTC reaches your target price!\n\n"
        "Available commands:\n"
        "/set - Set a new price alert\n"
        "/list - View your active alerts\n"
        "/remove - Remove an alert\n"
        "/price - Check current BTC price\n"
        "/help - Show this message"
    )
    await update.message.reply_text(welcome_message, parse_mode='Markdown')

# Help command
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "*How to use this bot:*\n\n"
        "1. Use /set to create a new price alert\n"
        "2. Choose whether you want alert when price goes ABOVE or BELOW your target\n"
        "3. Enter the target price in USD\n"
        "4. You'll receive a notification when BTC reaches that price!\n\n"
        "*Commands:*\n"
        "/set - Set new price alert\n"
        "/list - View all active alerts\n"
        "/remove - Remove an alert\n"
        "/price - Check current BTC price"
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

# Set alert command - starts the process
async def set_alert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [
            InlineKeyboardButton("📈 Above", callback_data="direction_above"),
            InlineKeyboardButton("📉 Below", callback_data="direction_below")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "Select alert type:",
        reply_markup=reply_markup
    )

# Handle direction selection
async def handle_direction(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    direction = query.data.split('_')[1]
    context.user_data['alert_direction'] = direction
    
    await query.edit_message_text(
        f"Selected: {'ABOVE' if direction == 'above' else 'BELOW'}\n\n"
        "Now, send me the target price in USD (e.g., 50000):"
    )
    
    # Set state to wait for price input
    context.user_data['awaiting_price'] = True

# Handle price input
async def handle_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('awaiting_price') or context.user_data.get('alert_set'):
        return
    
    try:
        target_price = float(update.message.text)
        direction = context.user_data['alert_direction']
        user_id = str(update.effective_user.id)
        
        # Load existing alerts
        alerts = load_alerts()
        
        # Initialize user's alerts if not exists or not a list
        if user_id not in alerts:
            alerts[user_id] = []
        elif not isinstance(alerts[user_id], list):
            alerts[user_id] = []
        
        # Create new alert
        alert = {
            'target_price': target_price,
            'direction': direction,
            'active': True,
            'created_at': datetime.now().isoformat()
        }
        
        alerts[user_id].append(alert)
        save_alerts(alerts)
        
        # Clear user data
        context.user_data['awaiting_price'] = False
        context.user_data.pop('alert_direction', None)
        context.user_data['alert_set'] = True

        
        current_price = get_btc_price()
        await update.message.reply_text(
            f"✅ Alert set successfully!\n\n"
            f"Target: ${target_price:,.2f} ({direction})\n"
            f"Current BTC Price: ${current_price:,.2f if current_price else 'N/A'}\n\n"
            f"I'll notify you when BTC reaches your target."
        )
        
    except ValueError:
        await update.message.reply_text("❌ Invalid price. Please send a valid number (e.g., 50000)")
    except Exception as e:
        logger.error(f"Error setting alert: {e}")
        await update.message.reply_text("❌ An error occurred. Please try again.")

# List active alerts
async def list_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = str(update.effective_user.id)
        alerts = load_alerts()
        
        if user_id not in alerts or not alerts[user_id]:
            await update.message.reply_text("You have no active alerts. Use /set to create one!")
            return
        
        active_alerts = [alert for alert in alerts[user_id] if alert.get('active', False)]
        
        if not active_alerts:
            await update.message.reply_text("You have no active alerts. Use /set to create one!")
            return
        
        message = "*Your Active Alerts:*\n\n"
        for i, alert in enumerate(active_alerts, 1):
            target = alert.get('target_price', 0)
            direction = alert.get('direction', 'unknown')
            message += f"{i}. ${target:,.2f} ({direction})\n"
        
        await update.message.reply_text(message, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error listing alerts: {e}")
        await update.message.reply_text("❌ An error occurred while listing alerts.")

# Remove alerts
async def remove_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = str(update.effective_user.id)
        alerts = load_alerts()
        
        if user_id not in alerts or not alerts[user_id]:
            await update.message.reply_text("You have no alerts to remove.")
            return
        
        active_alerts = [alert for alert in alerts[user_id] if alert.get('active', False)]
        
        if not active_alerts:
            await update.message.reply_text("You have no active alerts to remove.")
            return
        
        # Create keyboard with alert options
        keyboard = []
        for i, alert in enumerate(active_alerts):
            target = alert.get('target_price', 0)
            direction = alert.get('direction', 'unknown')
            keyboard.append([InlineKeyboardButton(
                f"${target:,.2f} ({direction})", 
                callback_data=f"remove_{i}"
            )])
        keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="remove_cancel")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            "Select which alert to remove:",
            reply_markup=reply_markup
        )
        
        context.user_data['awaiting_remove'] = True
    except Exception as e:
        logger.error(f"Error in remove alerts: {e}")
        await update.message.reply_text("❌ An error occurred. Please try again.")

# Handle removal selection
async def handle_removal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "remove_cancel":
            await query.edit_message_text("Alert removal cancelled.")
            context.user_data['awaiting_remove'] = False
            return
        
        user_id = str(query.from_user.id)
        alerts = load_alerts()
        
        if user_id in alerts and isinstance(alerts[user_id], list):
            alert_index = int(query.data.split('_')[1])
            active_alerts = [alert for alert in alerts[user_id] if alert.get('active', False)]
            
            if alert_index < len(active_alerts):
                removed_alert = active_alerts[alert_index]
                # Remove from main alerts list
                alerts[user_id] = [alert for alert in alerts[user_id] if alert != removed_alert]
                save_alerts(alerts)
                
                target = removed_alert.get('target_price', 0)
                direction = removed_alert.get('direction', 'unknown')
                await query.edit_message_text(
                    f"✅ Removed alert: ${target:,.2f} ({direction})"
                )
        
        context.user_data['awaiting_remove'] = False
    except Exception as e:
        logger.error(f"Error handling removal: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")

# Check current price
async def check_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price = get_btc_price()
    if price:
        await update.message.reply_text(
            f"💰 *Current BTC Price:*\n\n"
            f"${price:,.2f} USD\n"
            f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            parse_mode='Markdown'
        )
    else:
        await update.message.reply_text("❌ Unable to fetch BTC price. Please try again later.")

# Error handler
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Update {update} caused error {context.error}")

# Main function
async def main():
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("set", set_alert))
    application.add_handler(CommandHandler("list", list_alerts))
    application.add_handler(CommandHandler("remove", remove_alerts))
    application.add_handler(CommandHandler("price", check_price))
    
    # Add callback query handlers
    application.add_handler(CallbackQueryHandler(handle_direction, pattern="^direction_"))
    application.add_handler(CallbackQueryHandler(handle_removal, pattern="^remove_"))
    
    # Add message handler for price input
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_price))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Start the price monitoring task
    asyncio.create_task(price_monitor(application))
    
    # Start the bot
    print("Bot is running...")
    print("Press Ctrl+C to stop")
    
    await application.initialize()
    await application.start()
    await application.updater.start_polling()
    
    # Keep the bot running
    try:
        await asyncio.Event().wait()
    except KeyboardInterrupt:
        print("\nBot stopped by user")
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBot terminated")
