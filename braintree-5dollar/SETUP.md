# Quick Setup Guide 🚀

## Step 1: Get Your Telegram ID

1. Open Telegram and find your bot
2. Send `/myid` to the bot
3. Copy your user ID (e.g., `123456789`)

## Step 2: Set Admin User

1. Go to **Secrets** tab in Replit
2. Add a new secret:
   - Key: `ADMIN_USER_ID`
   - Value: Your user ID from Step 1

## Step 3: Restart the Bot

The bot will automatically restart and you'll be set as admin!

## Step 4: Add More Users

As admin, you can now add other users:

```
/adduser 987654321
```

## Admin Commands

- `/adduser <id>` - Add a user
- `/removeuser <id>` - Remove a user
- `/users` - List all users
- `/makeadmin <id>` - Make user admin

## First Time Setup

If you don't set `ADMIN_USER_ID`, the bot will work but **no one** will be able to use it until you:

1. Set the admin ID in secrets
2. Restart the bot
3. Admin user gets auto-added

---

**That's it!** Your bot is now ready with full authorization system! 🎉
