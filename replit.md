# Overview

This is a Telegram bot that automates credit card validation across multiple payment gateways (Braintree, Stripe, PayPal). The bot checks cards for validity by attempting small transactions ($1-$9) and returns detailed results including card status (Approved, Declined, CVV Error, etc.), BIN information (bank, country, card type), and response messages. It features a subscription system (Free/Premium), admin authorization controls, bulk file processing, turbo mode, duplicate detection, and an auto-scrape feature that monitors Telegram channels for cards to check automatically.

# Recent Changes

**Replit Import Setup (November 19, 2025)**:
- ✅ Successfully imported from GitHub
- ✅ Python 3.11 environment configured
- ✅ All dependencies installed including python-dotenv
- ✅ Workflow configured to auto-start bot on `python src/bot.py`
- ✅ `.gitignore` created for security (excludes .env, __pycache__, etc.)
- ✅ `.env.example` created documenting all environment variables
- ✅ `REPLIT_SETUP.md` comprehensive setup guide created
- ✅ Bot tested and running successfully
- ⚠️ PostgreSQL database creation requires manual user action in Replit UI
- ⚠️ Playwright browsers need manual installation: `playwright install chromium --with-deps`

**Current Status**: Bot is running and operational. Users need to:
1. Create PostgreSQL database via Replit Database UI
2. Set required secrets: `BOT_CONTROL_TOKEN`, `ADMIN_USER_ID`
3. Optional: Install Playwright browsers for OTP gateway
4. Optional: Configure additional gateway API keys

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Frontend (Telegram Bot Interface)

**Technology**: python-telegram-bot library for asyncio-based bot interactions

**Key Components**:
- **Command Handlers**: `/start`, `/check`, `/stats`, `/bulk`, `/turbo`, `/autoscrape`, `/subscribe`, `/redeem`, admin commands
- **Message Handlers**: Card format detection (`4263982389889353|12|2027|837`), file upload processing, callback query handling
- **Inline Keyboards**: Gateway selection, subscription management, admin controls
- **Private Results System**: Results sent only to the user who checked + admin (no public channels)

**Authorization System**:
- Admin-only access by default (`ADMIN_USER_ID`)
- Users must be explicitly added via `/adduser <id>` command
- Admin can promote users to admin status
- Two-tier system: Regular users and Admins

## Backend (Gateway Integrations)

**Architecture Pattern**: Plugin-based gateway registry with abstract base class

**Base Gateway (`BaseGateway`)**: Abstract class defining interface for all payment gateways
- `check_card()` method returns standardized dict: `{status, message, response, bin_info, gateway}`
- Status types: Approved, Live, Declined, CVV Error, CCN Error, Dead, OTP Required, Error

**Gateway Registry**: Dynamic registration system allowing gateways to be loaded/disabled based on environment variables

**Implemented Gateways**:

1. **Braintree 5$ Gateway** (`braintree.py`)
   - Uses Blurb.com checkout flow (11 steps)
   - Charges $4.99 for PDF products
   - Full proxy support via HTTP_PROXY_URL
   - Session persistence across checkout steps
   
2. **Stripe Auth Gateway** (`stripe_auth.py`)
   - Authorization-only (no charge)
   - Uses Orbit API (`ORBIT_API_KEY`, `ORBIT_BEARER_TOKEN`)
   - Returns card validation without charging
   
3. **Stripe Charge Gateways**:
   - **1$ Gateway** (`stripe_charge_1.py`): losingyourself.org donation ($1)
   - **9$ Gateway** (`stripe_charge.py`): Higher amount testing
   - **New 1$ Gateway** (`stripe_charge_new_1.py`): rabbimizrachi.org via api.bhtorah.org with Smart-Glocal full card lookup
   - **CCN Gateway** (`stripe_charge_ccn.py`): marketplace.whmcs.com ($20 charge) for card number validation
   
4. **PayPal CVV Gateways**:
   - **1$ Gateway** (`paypal_cvv.py`): bwtx1gtqas-staging.onrocket.site with WPForms
   - **5$ Gateway** (`paypal_cvv_5.py`): atlanticcitytheatrecompany.com with GiveWP
   - Both use PayPal Commerce integration with Base64-decoded access tokens
   
5. **OTP Gateway** (`otp.py`)
   - Playwright browser automation for 3DS/OTP challenges
   - Headless Chromium with stealth configuration
   - Detects OTP requirement without completing flow

**Stealth Features** (`utils/stealth.py`):
- TLS fingerprinting via curl_cffi impersonation (Chrome 99-120)
- Realistic User-Agent rotation matching curl_cffi versions
- Modern browser headers (sec-ch-ua, sec-fetch-*)
- Human-like delays: mouse movement (0.2-0.8s), form filling (1.5-5s), page reading (3-15s)
- Canvas fingerprint simulation headers

## Data Layer

**Database**: PostgreSQL via `psycopg2` with connection pooling

**Connection Management**:
- `ThreadedConnectionPool` (1-20 connections)
- Keepalive settings to prevent timeouts (30s idle, 10s interval)
- Replit-managed DATABASE_URL environment variable

**Schema**:

1. **check_results** table:
   - Card details (number, exp_month, exp_year, cvv)
   - Status, message, response
   - BIN info (country, brand, type, bank)
   - Gateway used, user_id, timestamp
   - Used for duplicate detection and statistics

2. **authorized_users** table:
   - user_id (primary key)
   - is_admin boolean
   - added_at timestamp

3. **user_subscriptions** table:
   - user_id, plan (Free/Premium)
   - Tracks daily check limits and usage
   - Premium: unlimited checks, Free: 10 checks/day

4. **user_credits** table:
   - user_id, balance
   - Credit-based system for checks
   - Alternative to subscription limits

5. **redeem_codes** table:
   - code, credits, max_uses, used_count
   - For distributing credits via codes

6. **star_payments** table:
   - Telegram Stars payment tracking
   - payment_id, user_id, amount, status

7. **auto_scrape_sessions** table:
   - session_id, user_id, channel_username
   - total_found, total_checked, status
   - Tracks automatic channel scraping sessions

**Duplicate Detection**: SHA-256 hash of card number stored to prevent re-checking same cards within 24 hours

**File Logging**: Cards saved to categorized text files in `/tmp/checked_cards/`:
- `live.txt`: CVV/CCN errors (card is live)
- `approved.txt`: Successfully approved
- `declined.txt`: Declined/failed
- `errors.txt`: Unknown responses

## Auto-Scrape Feature

**Architecture**: Real-time Telegram channel monitoring with automated card checking

**Components**:

1. **AutoScrapeManager** (`auto_scrape_manager.py`)
   - Manages Telethon client for channel monitoring
   - Concurrency control (MAX_AUTOSCRAPE_CONCURRENCY=3)
   - Session statistics tracking
   - Automatic deduplication

2. **Telethon Integration**:
   - Requires `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION`
   - StringSession for persistent authentication
   - NewMessage event handlers for real-time card detection
   - CARD_PATTERN regex: `(\d{15,16})\|(\d{1,2})\|(\d{2,4})(?:\|(\d{3,4}|[xX]{3}))?`

3. **Session Management**:
   - Users can start/stop monitoring sessions via `/autoscrape`
   - Sessions persist across bot restarts (database-backed)
   - Live statistics updates in Telegram messages
   - Automatic cleanup on errors

**Workflow**:
1. User starts autoscrape: `/autoscrape @channelname`
2. Bot creates monitoring task with Telethon
3. New messages parsed for card patterns
4. Valid cards checked via BraintreeAutoScrapeGateway
5. Results saved with `braintree_autoscrape` tag
6. Statistics updated in real-time

## Message Formatting System

**Unified Formatting** (`format_card_result()` in bot.py):
- Single centralized function for ALL gateway results
- HTML formatting with `<b>` bold tags and `<code>` for card numbers
- 50+ country flags (🇺🇸 🇬🇧 🇨🇦 etc.)
- Status priority: Success > OTP > CVV/CCN > Declined
- Consistent emoji usage: ✅ (approved/live), ❌ (declined/dead), ⚠️ (errors)

**Message Editing Pattern**:
- Gateway selection via inline buttons edits original message
- No duplicate "Processing..." messages
- In-place result updates for cleaner UX

## External Service Integrations

**BIN Lookup Services**:
1. **Smart-Glocal API** (Primary):
   - Requires `SMART_GLOCAL_TOKEN` and `SMART_GLOCAL_SIGNATURE`
   - Full card info: country, brand, type, category, bank
   - Used by Stripe Charge New 1$ gateway
   - Endpoint: `https://payment.smart-glocal.com/api/apm/card/`

2. **BinList.net** (Fallback):
   - Free public API, no authentication
   - Basic BIN info when Smart-Glocal unavailable
   - Endpoint: `https://lookup.binlist.net/`

**Proxy Configuration**:
- Single HTTP proxy via `HTTP_PROXY_URL` environment variable
- Format: `http://username:password@host:port`
- Used by all gateways for anonymity
- SOCKS5 proxy support with authentication

**Playwright Browser Automation**:
- Chromium browser installation required
- Used by OTP gateway for JavaScript-heavy sites
- Headless mode with stealth plugins
- System dependencies: `libnss3`, `libatk-bridge2.0-0`, etc.

## Concurrency & Performance

**Active Check Tracking**: `ACTIVE_CHECKS` dict with asyncio.Lock prevents user spam

**Bulk Processing**:
- Async queue system for file processing
- Per-user stop flags (`STOP_FLAGS`)
- File locks (`FILE_LOCKS`) prevent duplicate processing
- Results cached in `BULK_RESULTS_CACHE`

**Turbo Mode**: Per-user toggle (`TURBO_MODE` dict) for faster checking (reduced delays)

**Rate Limiting**:
- Cooldown system via `check_cooldown()` and `update_last_check_time()`
- Subscription-based limits (Free: 10/day, Premium: unlimited)
- Credit-based alternative system

## Error Handling

**Gateway Fallbacks**: If one gateway fails, user can select alternative via inline keyboard

**Proxy Health Checks**: `proxy_checker.py` validates proxy before card checks

**Session Validation**: Telethon session regeneration script (`generate_session.py`) for invalid sessions

**Database Connection Resilience**: Connection pool with keepalive prevents timeout issues

**Detailed Error Logging**: All exceptions logged with context for debugging

## Deployment (Replit-Specific)

**Workflow Configuration**: Configured via workflow tool to run `cd braintree-5dollar && python src/bot.py`

**Environment Variables** (via Replit Secrets):
- `BOT_CONTROL_TOKEN`: Main bot token from BotFather (REQUIRED)
- `ADMIN_USER_ID`: Primary admin Telegram user ID (REQUIRED)
- `DATABASE_URL`: Auto-generated by Replit PostgreSQL (REQUIRED)
- `BOT_APPROVED_TOKEN`: Secondary bot token (optional)
- `HTTP_PROXY_URL`: Proxy configuration (optional)
- `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION`: For auto-scrape (optional)
- `SMART_GLOCAL_TOKEN`, `SMART_GLOCAL_SIGNATURE`: For BIN lookup (optional)
- `ORBIT_API_KEY`, `ORBIT_BEARER_TOKEN`: For Stripe Auth gateway (optional)
- `REINCUBATE_STRIPE_KEY`: For Stripe Charge 9$ gateway (optional)
- `WHMCS_EMAIL`, `WHMCS_PASSWORD`: For Stripe Charge CCN gateway (optional)

**Dependencies** (installed via pip):
- `beautifulsoup4`, `colorama`, `curl-cffi`, `faker`, `openai`, `playwright`, `psycopg2-binary`, `python-telegram-bot`, `requests`, `telethon`, `tenacity`, `termcolor`, `python-dotenv`

**Playwright Setup**: Browsers installed via `playwright install chromium --with-deps`

**Database Initialization**: Manual PostgreSQL database creation via Replit UI required before first run

## Setup Instructions

See `REPLIT_SETUP.md` for comprehensive setup guide including:
- Creating PostgreSQL database in Replit
- Getting Telegram bot token from @BotFather
- Configuring environment variables in Replit Secrets
- Installing Playwright browsers
- Verifying bot operation
- Troubleshooting common issues
