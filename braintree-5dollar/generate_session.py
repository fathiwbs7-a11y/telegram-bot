#!/usr/bin/env python3
"""
Script to generate a new Telegram session string for AutoScrape feature.
Run this when the session gets invalidated.
"""
import os
from telethon import TelegramClient
from telethon.sessions import StringSession

# Get credentials from environment
API_ID = int(os.getenv('TELEGRAM_API_ID', '0'))
API_HASH = os.getenv('TELEGRAM_API_HASH', '')

def generate_session():
    """Generate a new Telegram session string"""
    
    if not API_ID or not API_HASH:
        print("❌ Error: TELEGRAM_API_ID and TELEGRAM_API_HASH not found in environment!")
        print("\nPlease make sure these secrets exist in Replit.")
        return
    
    print("=" * 60)
    print("🔐 TELEGRAM SESSION GENERATOR")
    print("=" * 60)
    print()
    print("This script will help you generate a new session string.")
    print()
    print(f"✅ API ID: {API_ID}")
    print(f"✅ API Hash: {API_HASH[:10]}...")
    print()
    print("You will need to:")
    print("1. Enter your phone number (with country code, e.g., +201234567890)")
    print("2. Enter the verification code sent to Telegram")
    print("3. Enter your 2FA password (if enabled)")
    print()
    print("=" * 60)
    print()
    
    # Create client with empty StringSession
    client = TelegramClient(StringSession(), API_ID, API_HASH)
    
    async def main():
        # Connect and get authorization
        await client.start()
        
        # Get the session string
        session_string = client.session.save()
        
        print()
        print("=" * 60)
        print("✅ SUCCESS! Session generated!")
        print("=" * 60)
        print()
        print("📋 Your new TELEGRAM_SESSION:")
        print()
        print(session_string)
        print()
        print("=" * 60)
        print()
        print("📝 Next steps:")
        print("1. Copy the session string above")
        print("2. Go to Replit Secrets (🔒 icon)")
        print("3. Find TELEGRAM_SESSION secret")
        print("4. Replace the old value with the new one")
        print("5. Restart the bot")
        print()
        print("=" * 60)
        
        await client.disconnect()
    
    with client:
        client.loop.run_until_complete(main())

if __name__ == '__main__':
    try:
        generate_session()
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user")
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
