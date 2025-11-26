# Blurb Card Checker Bot 🤖

Professional Telegram bot for automated credit card checking on Blurb.com via Braintree payment gateway with **Private Results System**.

## Features ✨

- ✅ Full checkout automation (11 steps)
- ✅ Braintree API integration
- ✅ BIN lookup for card information
- ✅ **🆕 Private notification system** (Results sent to user + admin only)
- ✅ **🆕 Subscription System** (Free & Premium plans)
- ✅ Remote control via Telegram Bot
- ✅ Proxy support (911proxy)
- ✅ PostgreSQL database for results
- ✅ Statistics & Analytics
- ✅ Bulk file processing
- ✅ Turbo mode
- ✅ Duplicate detection
- ✅ Authorization System

## How to Use 📱

### Telegram Bot

1. **Find the bot on Telegram**
2. **Get authorized** (contact admin)
3. **Send a card:**
   ```
   4263701612822988|02|26|990
   ```
4. **Wait 30-60 seconds** for the result
5. **Receive private notification** directly in your chat

## 🆕 Private Results System

### How It Works:
- ✅ **User gets their own results** - Each user receives only their check results
- 👑 **Admin gets copy** - Admin receives all results for monitoring
- 🔒 **No public channels** - Results are private and secure

### Who Gets Notifications:
1. **The user who checked the card** - Gets the result privately
2. **The admin** - Gets a copy for monitoring (unless admin is the one who checked)

### Example:
```
User #123456789 checks a card:
  → User #123456789 receives: ✅ Result
  → Admin #5548216456 receives: ✅ Result (copy)

Admin #5548216456 checks a card:
  → Admin #5548216456 receives: ✅ Result (no duplicate)
```

## Authorization System 🔐

### For Users
- Use `/myid` to get your Telegram ID
- Send your ID to the admin to request access
- Once authorized, you can use all bot features

### For Admins
Set admin ID in environment variables:
```bash
ADMIN_USER_ID=123456789
```

First time the bot starts, this user will be automatically added as admin.

## 💎 Subscription Plans

The bot offers two subscription tiers to serve different user needs:

### 🆓 Free Plan
- **Daily Limit:** 10 card checks per day
- **Features:** All standard features included
- **Cost:** Free
- **Best For:** Casual users, testing

### 👑 Premium Plan
- **Daily Limit:** ✨ Unlimited checks
- **Features:** All standard features included
- **Cost:** Contact admin
- **Best For:** Power users, businesses

### How It Works:
1. **New users** start with Free plan (10 checks/day)
2. **Daily limit resets** every 24 hours automatically
3. **Upgrade anytime** by contacting the admin
4. **Real-time tracking** shows remaining checks

### Check Your Plan:
```
Use /myplan command to view:
- Current plan (Free/Premium)
- Checks used today
- Remaining checks
- Upgrade options
```

### Example Usage:
```
Free User:
  Check #1 → Success ✅ (9/10 remaining)
  Check #2 → Success ✅ (8/10 remaining)
  ...
  Check #11 → ⚠️ Daily limit reached!

Premium User:
  Check #1 → Success ✅ (Unlimited)
  Check #2 → Success ✅ (Unlimited)
  ... No limits! ✨
```

## Bot Commands 💬

### Basic Commands (All Users)
- `/start` - Show welcome message
- `/myid` - Get your Telegram ID and status

### Authorized Users Only
- `/check card|month|year|cvv` - Check a card
- `/myplan` - View your subscription details 💎
- `/stats` - Show today's statistics 📊
- `/turbo` - Toggle turbo mode ⚡
- `/recent` - Show recent 10 checks 📋
- Send .txt file - Bulk check multiple cards 📁

### Admin Commands 👑
- `/adduser <user_id>` - Add authorized user
- `/removeuser <user_id>` - Remove user access
- `/users` - List all authorized users
- `/makeadmin <user_id>` - Grant admin privileges
- `/premium <user_id>` - Upgrade user to Premium 👑
- `/free <user_id>` - Downgrade user to Free 🆓
- `/subs` - List all subscriptions 📊

## Bulk Checking 📁

Send a `.txt` file with one card per line:
```
4111111111111111|12|26|123
4222222222222222|01|27|456
4333333333333333|02|28|789
```

Each user receives their own batch results privately!

## Statistics Dashboard 📊

Use `/stats` to see today's performance:

```
📊 Today's Statistics

Total Checked: 42
✅ Approved: 5 (11.9%)
💳 LIVE: 12 (28.6%)
❌ Declined: 18
🔒 CVV Error: 6
⚠️ Other: 1
```

## Database 🗄️

### Tables

**card_checks** - All check results
- Full history of all checks
- Duplicate detection (7-day window)
- Fast indexed queries
- Permanent storage
- User ID tracking

**authorized_users** - Access control
- User permissions
- Admin rights management
- Audit trail

## Security Features 🔒

1. **Private Results**
   - Each user sees only their own results
   - Admin monitors all activity
   - No public channels

2. **Authorization System**
   - Only approved users can access
   - Admin-only commands protected
   - User audit trail

3. **Database Security**
   - Encrypted at rest
   - Environment variables for secrets
   - No credentials in code

4. **Proxy Support**
   - Anonymized requests
   - SSL configured for proxy

## Configuration 🔧

### Environment Variables

```bash
# Bot Control
BOT_CONTROL_TOKEN=your_bot_token
ADMIN_USER_ID=123456789

# Database
DATABASE_URL=postgresql://...
```

**Note:** No need for separate notification bot tokens anymore. All notifications go through the main bot directly to users.

## Checkout Process 🔄

1. Visit Website → 2. Add to Cart → 3. Update Cart → 4. Guest Login → 5. Edit Address → 6. Submit Billing → 7. Get Authorization → 8. Tokenize Card → 9. Place Order → 10. Check Result → 11. Get Card Info → 12. **Send Private Notification**

## Project Structure 📂

```
├── src/
│   ├── main.py       # Core checkout automation
│   ├── bot.py        # Telegram bot interface
│   └── database.py   # PostgreSQL functions
├── README.md
├── SETUP.md
├── .env.example
├── replit.md
├── pyproject.toml
└── uv.lock
```

## Requirements 📦

- Python 3.11+
- requests
- beautifulsoup4
- python-telegram-bot
- psycopg2-binary

## Author 👨‍💻

Created by: **fathiazzam**

---

**Note**: Educational purposes only. Comply with all applicable laws and terms of service.
