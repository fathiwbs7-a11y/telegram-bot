import requests
import random
import string
import time
import os
import asyncio
from datetime import datetime

BIN_CACHE = {}


def get_smart_glocal_bin_info(bin_number):
    """
    Get BIN info from Smart-Glocal API
    Returns dict with country, brand, type, category, bank or None if failed
    """
    try:
        # Smart-Glocal credentials - fallback to hardcoded if env vars not set
        token = os.getenv('SMART_GLOCAL_TOKEN',
                          'eyJib3RJZCI6NTMxNDY1MzQ4MSwiYm90QWNjb3VudCI6IjhmMDgyY2NhZDFjNGY2OWRiYzY3OGZhNDA5OTI0ZmI2Y2RlNWNjMTAiLCJjdXN0b21lcklkIjo2NDA2MTc0OTE0LCJjdXN0b21lckxvY2FsZSI6ImVuIiwicHVibGljVG9rZW4iOiJkNTVjNDk4OGVlNjg4MjQzYTY5NzcyNzc1NTVmNGI5ZTJkZTc3Y2MwY2Q1ZWZjMWYxNDUyYWVhMjljYWI0Y2IzIn0=')
        signature = os.getenv('SMART_GLOCAL_SIGNATURE',
                              'c1eb3d464b054cf03f532d45206a2891dfaa4ec86b3c8ee03ce5497328d4bcce')

        url = f"https://payment.smart-glocal.com/api/apm/card/{bin_number}/{token}/{signature}"

        response = requests.get(url, timeout=10, verify=False)

        if response.status_code == 200:
            data = response.json()
            card_info_raw = data.get('cardInfo', {})

            if not card_info_raw:
                print("⚠️ Smart-Glocal returned empty cardInfo")
                return None

            # Map Smart-Glocal format to our standard format
            card_info = {
                'country': card_info_raw.get('country', 'Unknown').title(),
                'country_code': card_info_raw.get('countryCode', 'XX').upper(),
                'brand': card_info_raw.get('cardBrand', 'Unknown').upper(),
                'type': card_info_raw.get('cardType', 'Unknown').upper(),
                'category': card_info_raw.get('cardCategory', 'Unknown').title(),
                'bank': card_info_raw.get('bankName', 'Unknown').title()
            }

            print(f"✅ Smart-Glocal BIN Lookup successful!")
            print(f"Country: {card_info['country']} ({card_info['country_code']})")
            print(f"Brand: {card_info['brand']}")
            print(f"Type: {card_info['type']}")
            print(f"Category: {card_info['category']}")
            print(f"Bank: {card_info['bank']}")

            return card_info
        else:
            print(f"⚠️ Smart-Glocal returned status {response.status_code}")
            return None

    except requests.exceptions.Timeout:
        print("⚠️ Smart-Glocal API timeout")
        return None
    except Exception as e:
        print(f"⚠️ Smart-Glocal API error: {e}")
        return None


def validate_card_format(cc_number, exp_month, exp_year, cvv):
    """
    Validate card format and expiration date
    Returns (is_valid, error_message)
    """
    try:
        if not cc_number or not exp_month or not exp_year or not cvv:
            return False, "Missing card information"

        if not cc_number.isdigit():
            return False, "Invalid card format - Card number must be digits only"

        if len(cc_number) < 13 or len(cc_number) > 19:
            return False, "Invalid card format - Card number must be 13-19 digits"

        if not exp_month.isdigit() or not cvv.isdigit():
            return False, "Invalid format - Month and CVV must be digits"

        month = int(exp_month)
        if month < 1 or month > 12:
            return False, "Invalid expiration month (must be 01-12)"

        year_str = exp_year
        if len(year_str) == 2:
            year = int('20' + year_str)
        elif len(year_str) == 4:
            year = int(year_str)
        else:
            return False, "Invalid year format (use 2 or 4 digits)"

        current_date = datetime.now()
        current_year = current_date.year
        current_month = current_date.month

        if year < current_year or (year == current_year and month < current_month):
            return False, "Card expired"

        if year > current_year + 20:
            return False, "Invalid expiration year (too far in future)"

        return True, "Valid"

    except Exception as e:
        return False, f"Validation error: {str(e)}"


def get_card_info(card_number):
    """
    Get BIN information for a card number with caching
    Uses Smart-Glocal API first, falls back to binlist.net
    Returns dict with country, brand, type, category, bank
    """
    try:
        bin_number = card_number[:6]

        if bin_number in BIN_CACHE:
            print(f"✅ Using cached BIN info for {bin_number}")
            return BIN_CACHE[bin_number].copy()

        print(f"\n🔍 Looking up BIN: {bin_number}")
        print("=" * 60)

        # Try Smart-Glocal API first (primary source)
        card_info = get_smart_glocal_bin_info(bin_number)

        if card_info:
            BIN_CACHE[bin_number] = card_info.copy()
            print("=" * 60)
            return card_info

        # Fallback to binlist.net if Smart-Glocal failed
        print("⏳ Trying fallback: binlist.net...")
        url = f"https://lookup.binlist.net/{bin_number}"

        try:
            response = requests.get(url, timeout=15, verify=False)

            if response.status_code == 200:
                data = response.json()

                card_info = {
                    'country': data.get('country', {}).get('name', 'Unknown'),
                    'country_code': data.get('country', {}).get('alpha2', 'XX'),
                    'brand': data.get('scheme', 'Unknown').upper(),
                    'type': data.get('type', 'Unknown').upper(),
                    'category': data.get('brand', 'Unknown'),
                    'bank': data.get('bank', {}).get('name', 'Unknown')
                }

                BIN_CACHE[bin_number] = card_info.copy()

                print(f"✅ Fallback BIN Lookup successful!")
                print(f"Country: {card_info['country']} ({card_info['country_code']})")
                print(f"Brand: {card_info['brand']}")
                print(f"Type: {card_info['type']}")
                print(f"Category: {card_info['category']}")
                print(f"Bank: {card_info['bank']}")
                print("=" * 60)

                return card_info
            else:
                print(f"⚠️ Fallback BIN lookup returned status {response.status_code}")

        except requests.exceptions.Timeout:
            print("⚠️ Fallback BIN lookup timed out")
        except Exception as e:
            print(f"⚠️ Fallback BIN lookup error: {e}")

        # Both APIs failed, return default
        default_info = {
            'country': 'Unknown',
            'country_code': 'XX',
            'brand': 'Unknown',
            'type': 'Unknown',
            'category': 'Unknown',
            'bank': 'Unknown'
        }

        BIN_CACHE[bin_number] = default_info.copy()

        print("=" * 60)
        return default_info

    except Exception as e:
        print(f"Error getting card info: {e}")
        return {
            'country': 'Unknown',
            'country_code': 'XX',
            'brand': 'Unknown',
            'type': 'Unknown',
            'category': 'Unknown',
            'bank': 'Unknown'
        }


def generate_random_email():
    """Generate random Gmail address"""
    username = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
    return f"{username}@gmail.com"


def generate_random_name():
    """Generate random first and last name"""
    first_names = [
        'John', 'Michael', 'David', 'James', 'Robert', 'William', 'Richard', 'Thomas', 'Charles', 'Daniel',
        'Sarah', 'Jessica', 'Ashley', 'Emily', 'Olivia', 'Emma', 'Sophia', 'Isabella', 'Mia', 'Charlotte'
    ]

    last_names = [
        'Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller', 'Davis', 'Rodriguez', 'Martinez',
        'Anderson', 'Taylor', 'Thomas', 'Moore', 'Jackson', 'Martin', 'Lee', 'Thompson', 'White', 'Harris'
    ]

    return random.choice(first_names), random.choice(last_names)


def generate_random_phone():
    """Generate random US phone number"""
    area_code = random.randint(200, 999)
    prefix = random.randint(200, 999)
    line = random.randint(1000, 9999)
    return f"{area_code}-{prefix}-{line}"


def safe_request(request_func, max_retries=3, delay=1, step_name="Request"):
    """
    Execute a request and retry if status code is not 200
    """
    for attempt in range(max_retries):
        try:
            response = request_func()

            if response.status_code == 200:
                return response
            else:
                print(f"⚠️ {step_name} returned status {response.status_code} (attempt {attempt + 1}/{max_retries})")

                if attempt < max_retries - 1:
                    print(f"⏳ Retrying in {delay} second...")
                    time.sleep(delay)
                else:
                    print(f"❌ {step_name} failed after {max_retries} attempts")
                    return None

        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            print(f"⚠️ {step_name} connection error (attempt {attempt + 1}/{max_retries}): {str(e)}")

            if attempt < max_retries - 1:
                print(f"⏳ Retrying in {delay * 2} seconds...")
                time.sleep(delay * 2)
            else:
                print(f"❌ {step_name} failed after {max_retries} attempts")
                return None

        except Exception as e:
            print(f"❌ {step_name} unexpected error: {str(e)}")
            return None

    return None


def get_country_code_from_bin(card_number):
    """
    Get country code from BIN lookup
    Returns country code like 'US', 'EG', 'GB', etc.
    """
    card_info = get_card_info(card_number)
    country_code = card_info.get('country_code', 'US')

    if country_code == 'XX' or country_code == 'Unknown':
        country_code = 'US'

    return country_code


async def async_safe_request(request_func, step_name="Request", delay=2, success_codes=None, max_retries=None):
    """
    Execute an async request with retry until successful status code

    Args:
        request_func: Async function that returns a response object
        step_name: Name of the step for logging
        delay: Delay in seconds between retries
        success_codes: List of HTTP status codes to consider successful (default: [200, 201])
        max_retries: Maximum number of retries (None = infinite, for BIN lookup use 5)

    Returns:
        Response object or None if max retries reached
    """
    if success_codes is None:
        success_codes = [200, 201]

    attempt = 0
    while True:
        attempt += 1
        
        # Check max retries if specified
        if max_retries is not None and attempt > max_retries:
            print(f"❌ {step_name} failed: Max retries ({max_retries}) reached")
            return None
        
        try:
            response = await request_func()

            if response.status_code in success_codes:
                return response
            else:
                # Stop retry for 5xx server errors after 3 attempts (only for BIN lookup)
                if "BIN" in step_name and response.status_code >= 500 and attempt >= 3:
                    print(f"❌ {step_name} failed: Server error (5xx)")
                    print("The BIN lookup service is temporarily unavailable. Skipping...")
                    return None
                
                if max_retries is not None:
                    print(f"\n⚠️ {step_name} returned status {response.status_code} (Attempt #{attempt}/{max_retries})")
                else:
                    print(f"\n⚠️ {step_name} returned status {response.status_code} (Attempt #{attempt})")
                print(f"🔄 Retrying until success status ({success_codes})...")
                await asyncio.sleep(delay)

        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            if max_retries is not None:
                print(f"\n⚠️ {step_name} connection error (Attempt #{attempt}/{max_retries}): {str(e)}")
            else:
                print(f"\n⚠️ {step_name} connection error (Attempt #{attempt}): {str(e)}")
            print(f"🔄 Retrying in {delay} seconds...")
            await asyncio.sleep(delay)

        except Exception as e:
            if max_retries is not None:
                print(f"\n⚠️ {step_name} unexpected error (Attempt #{attempt}/{max_retries}): {str(e)}")
            else:
                print(f"\n⚠️ {step_name} unexpected error (Attempt #{attempt}): {str(e)}")
            print(f"🔄 Retrying in {delay} seconds...")
            await asyncio.sleep(delay)
