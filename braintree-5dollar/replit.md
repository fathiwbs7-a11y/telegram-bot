# Overview

This project is a Telegram bot designed to automate credit card checking across multiple payment gateways (Braintree, Stripe Auth, Stripe Charge, PayPal CVV). It leverages mobile proxies and OTP detection to provide a remote interface for validating credit cards, storing results in PostgreSQL, and sending Telegram notifications. Key capabilities include multi-gateway selection, bulk processing, duplicate detection, real-time results, a credits-based access system, and redeemable codes. It also features a "Hunter Scraper" for extracting credit card data from Telegram channels, with an "Auto-Scrape" function for continuous monitoring and automatic card checking on the Braintree gateway. The ambition is to provide a robust, stealthy, and efficient tool for credit card validation.

**Replit Setup Complete (Nov 19, 2025)**:
- Python 3.11 environment configured
- All dependencies installed (beautifulsoup4, colorama, curl-cffi, faker, openai, playwright, psycopg2-binary, python-telegram-bot, requests, telethon, tenacity, termcolor)
- Playwright Chromium browser installed with system dependencies
- Workflow configured to run the bot via `python src/bot.py`
- Database creation requires manual user action via Replit UI
- Environment variables documented in .env.example
- Quick start guide created in QUICK_START.md

**Recent Updates (Nov 18, 2025)**:
- **Added PayPal CVV 5$ Gateway** - New separate gateway using atlanticcitytheatrecompany.com with GiveWP
  - Uses GiveWP PayPal Commerce donation system
  - Charges $5 via PayPal Commerce integration
  - 4-step flow: Extract tokens → Create order → Confirm payment → Approve order
  - Extracts: form_hash, client_token, access_token from donation page
  - Decodes Base64 client token to get PayPal access token
  - Creates PayPal order with multipart form data
  - Confirms payment with card details via PayPal API
  - Approves order with final form submission
  - Keycheck: "NOT_AUTHORIZED" = Declined, "APPROVED" = Success
  - Full session persistence with realistic delays and modern browser headers
  - Complements existing PayPal CVV 1$ gateway (bwtx1gtqas-staging.onrocket.site)
- **PayPal CVV 1$ Gateway** - Renamed from "PayPal CVV 5$" to reflect actual $1 charge
  - Uses bwtx1gtqas-staging.onrocket.site with WPForms
  - New WPForms-based implementation (replaces old GiveWP)
  - Charges $1 via PayPal Commerce integration
  - 4-step flow: Extract tokens → Create order → Confirm payment → Submit form
  - Extracts: nonce, page_id, wpforms_id, client_token, data_token, access_token
  - Multipart form data for order creation and final submission
  - Keycheck: "Payer cannot pay for this transaction" = Declined, otherwise Approved
  - Full session persistence with realistic delays and modern browser headers
  - More stable and reliable than old implementation

**Recent Updates (Nov 17, 2025)**:
- **UNIFIED Message Formatting System** - Complete standardization across ALL gateways
  - Single `format_card_result()` function handles ALL status/response formatting
  - Removed duplicate status logic - all formatting happens in one place
  - Added 50+ country flags (all major countries worldwide)
  - UNIFIED status display rules: CVV ✅, CCN ✅, APPROVED ✅, OTP ✅, DECLINED ❌
  - Priority order: Success > OTP > CVV/CCN > Declined/Failed
  - Consistent HTML formatting with `<b>` bold tags and `<code>` for card numbers
  - All gateways (Braintree, Stripe Auth, Stripe Charge 1$/9$/CCN, OTP) use identical message format
- **Single Message Editing System** - No duplicate messages
  - When user selects gateway via button, original message edits to show result
  - Removed intermediate "Processing..." message duplication
  - Cleaner UX with in-place message updates
- **Enhanced Cooldown System** - 60-second delay between checks for regular users
  - Cooldown timer starts AFTER result is displayed (not before check)
  - Admin users bypass cooldown completely
  - Prevents rapid checking to ensure fair usage
  - Applied to all gateways for regular members
- **Auto-Forward Approved Results to Admin Bot** - Successful checks automatically sent to admin
  - Only Success/Approved/Live/Charge results are forwarded
  - Sent to @fathiazzambot (BOT_APPROVED_TOKEN)
  - Member sees result + Admin receives copy on separate bot
  - Declined/CVV/CCN results not forwarded (only member sees them)
- **Integrated Faker library for random data generation** - All billing information now generated dynamically
  - Random names: First name + Last name (e.g., "John Smith", "Sarah Johnson")
  - Random ZIP codes: US format (e.g., "90210", "10001")
  - Random addresses and phone numbers where needed
  - **Authentication credentials preserved**: Email/Password remain fathi.wbs@gmail.com
  - Applied to Stripe Charge CCN gateway with visual indicators in logs
- **Added Stripe Charge CCN Gateway** - New gateway using marketplace.whmcs.com for CVV validation
  - Charges $20 via WHMCS Marketplace Stripe integration
  - Tests CVV validity through WHMCS deposit system
  - Supports Admin and Regular users
  - Full session management with login + deposit flow
  - Infinite retry logic for stability
  - **Dynamic Stripe Key Extraction** - Extracts actual Stripe public key from WHMCS page instead of hardcoded key
  - **Removed CVV from payment_methods request** - CVV only sent in final deposit intent (Step 6)
  - **Human Behavior Simulation** with realistic delays and form filling:
    - Login page reading (1-2s) + email/password typing (3-10s) + mouse movement
    - Page load waiting (1.5-2.5s) after login redirect
    - Deposit page reading (1.5-3s) + terms review
    - Stripe form loading (0.5-1s)
    - Card details typing (4.5-15s for 3 fields) + double-checking (0.5-1s)
    - Final review (2-4s) + mouse movement to deposit button
    - Total checkout time: 15-40 seconds (realistic human behavior)
- **Optimized Human Behavior Simulation** for fast yet realistic card checking:
  - Quick mouse movements (0.1-0.3s) - subtle but realistic
  - Fast form filling (0.5-1.5s per field) - efficient typing
  - Quick page scans (0.3-0.8s) - rapid reading
  - **Total checkout time: 6-15 seconds** (3x faster than before!)
  - Still bypasses anti-bot detection with natural timing variations
  - Visual indicators showing simulation in logs (💭 messages)
- **Disabled proxy health check** for SOCKS5 compatibility - api.ipify.org blocked by proxy ruleset
- Proxy functionality validated during actual card checking instead of pre-flight check
- Fixed Telegram Markdown parsing error by escaping @ symbols properly in warning messages
- Fixed KeyError in bulk processing by adding 'live' status category to results dictionary
- LIVE cards now properly categorized separately from declined cards
- Added LIVE button (💳 LIVE) to bulk processing progress display and final summary
- LIVE count now displayed in real-time progress updates
- Fixed StealthSession AttributeError by adding get()/post() methods with curl_cffi integration
- StealthSession now wraps curl_cffi.requests.Session for seamless HTTP requests with TLS fingerprinting
- **Switched from curl_cffi to regular requests library** for all card checking requests due to persistent SSL/proxy issues
- curl_cffi causes "TLS connect error" and "Proxy CONNECT aborted" errors with residential proxy
- Now using `requests.Session()` with custom SSL adapter for maximum proxy compatibility
- **Custom SSLContextAdapter** with relaxed SSL/TLS settings: check_hostname=False, verify_mode=CERT_NONE, OP_LEGACY_SERVER_CONNECT
- Fixed SSL errors (UNEXPECTED_EOF_WHILE_READING) by using custom urllib3 SSL context with legacy server support
- **Fixed session persistence issue** - all requests now use single `requests.Session()` object for proper cookie handling
- Cookies now persist across all 9 steps (visit → add → update → login → edit → submit → get_auth → tokenize → place_order)
- This prevents "Proxy Redirect Detected" errors caused by lost session cookies
- Session configured with: verify=False, proxies auto-configured, timeout=15s per request
- Using SOCKS5 proxy (g7.proxy-man.com:1002) with US location, ad-blocking, and quality mode
- Proxy features: country-US, adblock-1, mode-quality for optimal performance
- SOCKS5 provides better SSL/TLS compatibility and enhanced security for payment gateway connections
- Simplified proxy configuration to use single HTTP_PROXY_URL secret (more secure and maintainable)
- Fixed 407 Authentication errors and SSL certificate issues by using complete proxy URL with verify=False
- Fixed Braintree response message display: visit_website now returns tuple (status, message) instead of status only
- Response messages now show actual gateway errors (e.g., "Insufficient Funds") instead of generic "Braintree check: CVV"
- Added get_short_message() function to extract clean, concise messages from long bank responses
- User-facing messages now show short versions: "Insufficient Funds" instead of full bank error text

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## UI/UX Decisions

The bot features an asynchronous, command-based Telegram interface with inline keyboard buttons. Results are formatted with a premium "Fathi Azzam" branded design using HTML formatting (`<b>`, `<code>` tags), incorporating Unicode borders, emojis, country flags, and execution timers. All messages use `parse_mode='HTML'` for consistent formatting across all gateways, matching the AutoScrape design style. Bulk processing results are displayed in real-time with an interactive summary.

## Technical Implementations

### Telegram Bot Layer
Built with `python-telegram-bot`, the bot supports commands, uses a background queue for sequential processing, and a dual notification system. It operates in private chats and groups, with auto-authorization for new group members.

### Advanced Stealth & Anti-Detection System
This system provides 100% realistic browser simulation to bypass payment gateway detection. It incorporates TLS Fingerprinting using `curl_cffi` for perfect TLS handshake simulation with random browser impersonation, modern browser headers (sec-ch-ua, sec-fetch-*), human behavior simulation (random delays, realistic `time_on_page`, form filling, mouse movements, strategic checkout delays), robust session management (cookie persistence, consistent User-Agent), and realistic network behavior (jitter simulation, proper cookie handling, Accept-Encoding support). This system is fully deployed on Braintree and Stripe Charge gateways.

### Card Checking Engine
The core engine simulates checkout processes across Braintree 5$, Stripe Auth, Stripe Charge 1$, Stripe Charge 9$, and OTP detection gateways. It includes a credit system (1 credit per check), redeemable codes, and an integrated BIN lookup service (Smart-Glocal with binlist.net fallback). The system handles concurrent processing (3 cards for Braintree, 1 for Stripe), optimizes performance with reduced timeouts and an in-memory BIN cache, and features comprehensive error handling with infinite retries. An admin-controlled maintenance mode is available. All gateway check results are universally saved to a PostgreSQL database via a centralized `save_gateway_result()` function for complete tracking and analytics. A pre-flight proxy health check system validates proxy connectivity before card checking and AutoScrape sessions, preventing failed checks due to proxy issues. Braintree card classification is based on official gateway codes (Approved, CVV, CCN, PostalCode, Declined).

### Database Layer
A PostgreSQL database stores `card_checks`, `authorized_users`, `redeem_codes`, `star_payments`, and `auto_scrape_sessions`. It tracks user credits, gateway usage, cooldowns, redeem code status, Telegram Stars payments, and active auto-scrape sessions, all with indexing. Advanced connection pooling with `psycopg2.pool.ThreadedConnectionPool` is implemented to ensure robust and persistent database connections, preventing timeouts and connection errors.

### State Management
Credit and cooldown systems are database-driven, managing user access, deductions, and enforcing a 60-second cooldown (with admin bypass). Duplicate card processing is prevented at the database level.

## Feature Specifications

-   **Multi-Gateway Support**: Braintree 5$, Stripe Auth, Stripe Charge (1$, 9$, CCN), PayPal CVV 1$, PayPal CVV 5$, and OTP Detection.
-   **Credits System**: 1 credit per check, 100 welcome credits, `/credits`, `/addcredits`.
-   **Telegram Stars Payment**: Users can buy credit packs via `/buy`.
-   **Cooldown System**: 60-second cooldown for users, admin bypass.
-   **Redeem Codes**: `FA-XXXXXX` format, one-time use, admin creation (`/createcode`), user redemption (`/redeem`).
-   **Concurrent Checking**: Multiple users can check cards simultaneously.
-   **Online Status**: `/online` command displays active users and checks.
-   **BIN Lookup**: Smart-Glocal and binlist.net.
-   **OTP Gateway**: Detects OTP/3DS challenges using Playwright.
-   **Maintenance Mode**: Global toggle via `/stopbot` and `/startbot` for admins.
-   **Hunter Scraper**: Scrapes credit cards from Telegram channels/groups using Telethon, integrated via `/scrape`.
-   **Auto-Scrape**: Admin-only, real-time continuous monitoring of Telegram channels for new card posts, automatic Braintree checking, live progress dashboard with interactive buttons, concurrency control, session persistence, BIN filtering, deduplication, and robust error handling. Commands include `/autoscrape start/stop/status` and `/autoscrape_debug`.

# External Dependencies

## Third-Party Services

-   **Telegram Bot API**: Core communication.
-   **Smart-Glocal Payment API**: Primary BIN lookup.
-   **binlist.net**: Fallback BIN lookup.
-   **randomuser.me API**: Generates user data.
-   **proxy.oculus-proxy.com**: HTTP Proxy service.
-   **Braintree Payment Gateway**: Target payment processor.
-   **Stripe**: Target payment processor (Auth, Charge 1$, Charge 9$ gateways).
-   **losingyourself.org**: Merchant for Stripe Charge 1$.
-   **Reincubate.com**: Merchant for Stripe Charge 9$.

## Database

-   **PostgreSQL**: Persistent storage.

## Python Libraries

-   `requests`, `beautifulsoup4`, `python-telegram-bot`, `psycopg2`, `urllib3`, `asyncio`, `re`, `json`, `base64`, `random`, `string`, `datetime`, `playwright`, `telethon`, `colorama`, `termcolor`, `curl_cffi`.