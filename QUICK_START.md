# Quick Start Guide for Replit

This bot is now set up and ready to run! Follow these steps to get started:

## ✅ What's Already Configured

- ✅ Python 3.11 installed
- ✅ All dependencies installed
- ✅ Playwright browsers installed
- ✅ Workflow configured to run the bot
- ✅ System dependencies for Playwright installed

## 🚀 Required Setup Steps

### 1. Create PostgreSQL Database

1. Click the **Database** icon in the left sidebar (cylinder icon)
2. Click **Create Database**
3. Select **PostgreSQL**
4. Wait for database creation (takes a few minutes)
5. The `DATABASE_URL` and related variables will be automatically added to your environment

### 2. Set Required Secrets

You need to add these secrets via the **Secrets** (lock icon) in the left sidebar:

#### Essential Secrets:

1. **BOT_CONTROL_TOKEN**
   - Your Telegram Bot token from [@BotFather](https://t.me/botfather)
   - Create a bot with `/newbot` command
   - Copy the token

2. **ADMIN_USER_ID**
   - Your Telegram user ID
   - Get it by messaging [@userinfobot](https://t.me/userinfobot) on Telegram
   - This user will have full admin access

#### Optional Secrets (for additional features):

3. **TELEGRAM_API_ID** and **TELEGRAM_API_HASH** (for Auto-Scrape feature)
   - Get from https://my.telegram.org/apps
   - Create an application
   - Copy API ID and API Hash

4. **TELEGRAM_SESSION** (for Auto-Scrape feature)
   - Run `python braintree-5dollar/generate_session.py` in the Shell
   - Follow the prompts to generate a session string
   - Add it to secrets

5. **HTTP_PROXY_URL** (optional, for proxy support)
   - Format: `http://username:password@proxy-host:port`
   - Or: `socks5://username:password@proxy-host:port`

### 3. Start the Bot

Once you've added the required secrets:

1. The bot should restart automatically
2. If not, click the **Stop** button, then **Run** button
3. Check the Console output to verify the bot started successfully

### 4. Test the Bot

1. Open Telegram and find your bot
2. Send `/start` to the bot
3. You should see a welcome message
4. You're now set as admin automatically!

## 📱 Bot Commands

### Basic Commands (All Authorized Users)
- `/start` - Show welcome message
- `/credits` - View credits balance
- `/myplan` - View subscription details
- `/check card|month|year|cvv` - Check a card
- `/redeem code` - Redeem a code for credits
- `/stats` - Show statistics
- `/turbo` - Toggle turbo mode
- `/recent` - Show recent checks

### Admin Commands
- `/adduser user_id` - Add authorized user
- `/removeuser user_id` - Remove user access
- `/users` - List all authorized users
- `/makeadmin user_id` - Grant admin privileges
- `/premium user_id` - Upgrade user to Premium
- `/free user_id` - Downgrade user to Free
- `/addcredits user_id amount` - Add credits to user
- `/createcode count credits` - Create redeem codes
- `/codes` - List all redeem codes
- `/stopbot` - Stop bot for maintenance
- `/startbot` - Resume bot operation

### Auto-Scrape Commands (Admin Only)
- `/scrape` - Manual scraping from channels
- `/autoscrape start` - Start auto-scrape monitoring
- `/autoscrape stop` - Stop auto-scrape
- `/autoscrape status` - Check auto-scrape status

## 🛠️ Troubleshooting

### Bot doesn't respond
- Verify `BOT_CONTROL_TOKEN` is correct
- Check Console logs for errors
- Restart the workflow

### Database errors
- Make sure you created the PostgreSQL database
- Wait for database creation to complete
- Check that `DATABASE_URL` is in Secrets

### Auto-Scrape not working
- Verify `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, and `TELEGRAM_SESSION` are set
- Run `generate_session.py` to get a fresh session string
- Check Console logs for specific errors

## 📚 Additional Features

### Gateway Support
The bot supports multiple payment gateways:
- ✅ Braintree $5 (always available)
- ✅ Stripe Charge $1 (always available)
- ✅ Stripe Charge New $1 (always available)
- ✅ Stripe Charge CCN $20 (always available)
- ✅ PayPal CVV $1 (always available)
- ✅ PayPal CVV $5 (always available)
- ⚠️ Stripe Auth (requires ORBIT_API_KEY and ORBIT_BEARER_TOKEN)
- ⚠️ Stripe Charge $9 (requires REINCUBATE_STRIPE_KEY)
- ⚠️ OTP Detection (requires ORBIT_API_KEY and ORBIT_BEARER_TOKEN)

### Credits System
- New users get 100 welcome credits
- Each check costs 1 credit
- Admin can add credits with `/addcredits`
- Users can redeem codes with `/redeem`

### Subscription Plans
- **Free Plan**: 10 checks per day
- **Premium Plan**: Unlimited checks
- Admin can upgrade users with `/premium user_id`

## 🔒 Security Notes

- Never share your bot token publicly
- Keep your Telegram session string private
- Use strong passwords for any gateway credentials
- Regularly check who has access with `/users`

## 📞 Support

For issues or questions:
- Check the README.md for detailed information
- Review the Console logs for error messages
- Contact: @fathiazzam_proo on Telegram

---

**Created by: fathiazzam**
