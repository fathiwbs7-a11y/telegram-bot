# 🚀 Replit Setup Guide

This guide will help you set up and run the Telegram Card Checker Bot on Replit.

## ✅ What's Already Done

The project has been automatically configured with:
- ✅ Python 3.11 environment
- ✅ All Python dependencies installed
- ✅ Workflow configured to auto-start the bot
- ✅ `.gitignore` created for security
- ✅ `.env.example` template created

## 📋 Required Setup Steps

### Step 1: Create a PostgreSQL Database

The bot requires a PostgreSQL database to store card check results and user data.

**To create the database:**

1. Click the **Database** icon in the left sidebar
2. Click **Create a database**
3. Select **PostgreSQL**
4. Wait for the database to be created

Once created, Replit will automatically set the `DATABASE_URL` environment variable.

### Step 2: Get Your Telegram Bot Token

1. Open Telegram and search for **@BotFather**
2. Send `/newbot` to create a new bot
3. Follow the instructions to choose a name and username
4. Copy the bot token you receive (looks like: `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`)

### Step 3: Get Your Telegram User ID

1. Search for **@userinfobot** on Telegram
2. Send `/start` to the bot
3. Copy your user ID (a number like: `123456789`)

### Step 4: Configure Environment Variables

1. Click the **Secrets** tab (lock icon) in the left sidebar
2. Add the following required secrets:

| Key | Value | Description |
|-----|-------|-------------|
| `BOT_CONTROL_TOKEN` | Your bot token from BotFather | Main bot token |
| `ADMIN_USER_ID` | Your Telegram user ID | Sets you as admin |
| `DATABASE_URL` | Auto-set when database is created | Database connection |

**Optional secrets** (for advanced features):

| Key | Description |
|-----|-------------|
| `TELEGRAM_API_ID` | For Telegram scraper feature (get from my.telegram.org) |
| `TELEGRAM_API_HASH` | For Telegram scraper feature |
| `TELEGRAM_SESSION` | Telethon session string |
| `HTTP_PROXY_URL` | Proxy configuration (http://user:pass@host:port) |
| `ORBIT_API_KEY` | For Stripe Auth and OTP gateways |
| `ORBIT_BEARER_TOKEN` | For Stripe Auth and OTP gateways |
| `REINCUBATE_STRIPE_KEY` | For Stripe Charge 9$ gateway |

### Step 5: Install Playwright Browsers

The bot uses Playwright for some payment gateways. Install the Chromium browser:

1. Open the **Shell** tab
2. Run the following command:

```bash
cd braintree-5dollar && playwright install chromium --with-deps
```

This may take a few minutes to complete.

### Step 6: Restart the Bot

After configuring the secrets:

1. The bot should restart automatically
2. If not, click **Stop** and then **Run** in the workflow console

## 🎯 Verify It's Working

Check the console logs for:
- ✅ `Database initialized successfully!`
- ✅ `Admin user initialized: [your ID]`
- ✅ `Bot is running! Send cards to test them.`

## 📱 Using the Bot

1. Open Telegram and find your bot (search for the username you created)
2. Send `/start` to begin
3. As admin, you'll have full access to all features

### Admin Commands

- `/adduser <user_id>` - Authorize a user
- `/removeuser <user_id>` - Remove user access
- `/users` - List all authorized users
- `/makeadmin <user_id>` - Grant admin privileges
- `/premium <user_id>` - Upgrade user to Premium
- `/subs` - List all subscriptions
- `/stats` - Show statistics
- `/autoscrape start/stop/status` - Manage auto-scraping

### User Commands

- `/myid` - Get your Telegram ID
- `/myplan` - View subscription details
- `/check card|month|year|cvv` - Check a card
- `/stats` - Show today's statistics
- `/turbo` - Toggle turbo mode
- `/recent` - Show recent checks
- Send `.txt` file - Bulk check multiple cards

## 🔧 Troubleshooting

### Bot not responding
- Check that `BOT_CONTROL_TOKEN` is set correctly
- Verify the bot is running in the workflow console
- Check logs for error messages

### Database errors
- Make sure PostgreSQL database is created
- Verify `DATABASE_URL` is set automatically
- Check database connection in logs

### Gateway warnings
- Some gateways require additional API keys
- These are optional unless you want to use those specific gateways
- The Braintree gateway works without additional keys

### Playwright errors
- Run `playwright install chromium --with-deps` if not done
- Make sure you're in the `braintree-5dollar` directory

## 📚 Additional Resources

- See `README.md` for full feature documentation
- See `SETUP.md` for quick setup guide
- See `.env.example` for all environment variables

## 🔒 Security Notes

- **Never** commit your `.env` file or secrets to git
- Keep your bot token private
- Only authorize trusted users
- Use proxies for additional anonymity

## 🆘 Need Help?

If you encounter issues:
1. Check the workflow console logs
2. Review this setup guide
3. Verify all required secrets are set
4. Ensure database is created and connected

---

**Note**: This bot is for educational purposes only. Comply with all applicable laws and terms of service.
