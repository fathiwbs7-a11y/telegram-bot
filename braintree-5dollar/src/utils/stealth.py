"""
Advanced stealth utilities for realistic payment gateway simulation
Includes TLS fingerprinting, browser fingerprinting, and behavioral patterns
"""

import random
import time
import asyncio
from typing import Dict, Any

# Chrome User-Agents matching curl_cffi supported versions (99-120)
# CRITICAL: These MUST match get_curl_cffi_impersonate() versions for consistent fingerprinting
REALISTIC_USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/107.0.0.0 Safari/537.36',
]

# Supported Chrome versions matching curl_cffi
CHROME_VERSIONS = ['120.0.0.0', '119.0.0.0', '116.0.0.0', '110.0.0.0', '107.0.0.0', '104.0.0.0', '101.0.0.0', '99.0.4844.51']
PLATFORMS = ['Windows', 'macOS', 'Linux']

def get_random_user_agent():
    """Get a realistic random User-Agent"""
    return random.choice(REALISTIC_USER_AGENTS)

def get_modern_sec_headers(user_agent: str, referer: str = None) -> Dict[str, str]:
    """
    Generate modern browser security headers (sec-ch-ua, sec-fetch-*)
    These headers are critical for Chrome 90+ fingerprinting
    """
    # Extract Chrome version from user agent
    chrome_version = '131'
    if 'Chrome/' in user_agent:
        try:
            chrome_version = user_agent.split('Chrome/')[1].split('.')[0]
        except:
            chrome_version = '131'
    
    # Detect platform
    platform = 'Windows'
    platform_version = '15.0.0'
    if 'Mac' in user_agent:
        platform = 'macOS'
        platform_version = '14.1.0'
    elif 'Linux' in user_agent:
        platform = 'Linux'
        platform_version = '6.5.0'
    elif 'Windows NT 11' in user_agent:
        platform_version = '10.0.0'
    
    headers = {
        'sec-ch-ua': f'"Chromium";v="{chrome_version}", "Google Chrome";v="{chrome_version}", "Not?A_Brand";v="99"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': f'"{platform}"',
        'sec-ch-ua-platform-version': f'"{platform_version}"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-site' if referer else 'same-origin',
        'upgrade-insecure-requests': '1',
    }
    
    return headers

def get_canvas_fingerprint_headers() -> Dict[str, str]:
    """
    Simulate canvas/WebGL fingerprinting headers
    These make the request look like it came from a real browser with GPU
    """
    return {
        'dnt': '1',
        'viewport-width': str(random.randint(1920, 3840)),
        'device-memory': str(random.choice([4, 8, 16, 32])),
    }

async def random_delay(min_seconds: float = 0.3, max_seconds: float = 2.5):
    """
    Add random human-like delay between actions
    Simulates realistic user behavior (reading, thinking, typing)
    """
    delay = random.uniform(min_seconds, max_seconds)
    await asyncio.sleep(delay)

def random_delay_sync(min_seconds: float = 0.3, max_seconds: float = 2.5):
    """Synchronous version of random delay"""
    delay = random.uniform(min_seconds, max_seconds)
    time.sleep(delay)

def get_realistic_time_on_page() -> int:
    """
    Generate realistic time spent on page (in milliseconds)
    Simulates human behavior: reading form, filling fields, etc.
    """
    # Most users spend 30-180 seconds on payment pages
    return random.randint(30000, 180000)

def get_realistic_typing_intervals() -> list:
    """
    Generate realistic typing intervals for form fields
    Simulates human typing speed variations
    """
    # Average typing speed: 40-80 words per minute
    # That's 200-500ms per character with variations
    intervals = []
    for _ in range(random.randint(10, 20)):
        intervals.append(random.randint(150, 600))
    return intervals

def get_full_realistic_headers(
    user_agent: str = None,
    referer: str = None,
    origin: str = None,
    include_canvas: bool = True
) -> Dict[str, str]:
    """
    Generate complete set of realistic browser headers
    Combines User-Agent, sec-* headers, and canvas fingerprinting
    """
    if not user_agent:
        user_agent = get_random_user_agent()
    
    headers = {
        'User-Agent': user_agent,
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9,ar;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br, zstd',
        'Connection': 'keep-alive',
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache',
    }
    
    # Add modern sec-ch-ua headers
    headers.update(get_modern_sec_headers(user_agent, referer))
    
    # Add canvas fingerprint headers
    if include_canvas:
        headers.update(get_canvas_fingerprint_headers())
    
    # Add referer and origin if provided
    if referer:
        headers['Referer'] = referer
    if origin:
        headers['Origin'] = origin
    
    return headers

def get_curl_cffi_impersonate() -> str:
    """
    Get random browser impersonation for curl_cffi
    This provides perfect TLS fingerprinting
    CRITICAL: Only returns versions that match REALISTIC_USER_AGENTS pool
    """
    # MUST match the Chrome versions in REALISTIC_USER_AGENTS above
    versions = [
        'chrome120',
        'chrome119',
        'chrome116',
        'chrome110',
        'chrome107',
    ]
    return random.choice(versions)

# Session management for cookie persistence
class StealthSession:
    """
    Maintains cookies and headers across requests
    Simulates a real browser session with curl_cffi for TLS fingerprinting
    CRITICAL: Ensures User-Agent and TLS impersonation match perfectly
    """
    def __init__(self):
        from curl_cffi import requests as curl_requests
        
        self.cookies = {}
        # Choose Chrome version once per session for consistency
        self.chrome_version = random.choice(['120', '119', '116', '110', '107'])
        # Generate matching User-Agent
        self.user_agent = self._get_matching_user_agent()
        # Generate matching curl_cffi impersonate string
        self.impersonate = f'chrome{self.chrome_version}'
        self.session_start = time.time()
        
        # Create curl_cffi session for actual HTTP requests
        self._session = curl_requests.Session()
    
    def _get_matching_user_agent(self) -> str:
        """Get User-Agent matching the selected Chrome version"""
        ua_templates = {
            '120': [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            ],
            '119': [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            ],
            '116': [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36',
                'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36',
            ],
            '110': [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36',
            ],
            '107': [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/107.0.0.0 Safari/537.36',
            ],
        }
        return random.choice(ua_templates.get(self.chrome_version, ua_templates['120']))
    
    def update_cookies(self, response_cookies):
        """Update cookies from response"""
        if hasattr(response_cookies, 'items'):
            self.cookies.update(response_cookies)
    
    def get_session_duration(self) -> int:
        """Get current session duration in milliseconds"""
        return int((time.time() - self.session_start) * 1000)
    
    def get_headers(self, referer: str = None, origin: str = None) -> Dict[str, str]:
        """Get headers with consistent User-Agent for this session"""
        return get_full_realistic_headers(
            user_agent=self.user_agent,
            referer=referer,
            origin=origin
        )
    
    def get(self, url, **kwargs):
        """
        Make GET request using curl_cffi with TLS fingerprinting
        Automatically applies impersonate parameter
        """
        if 'impersonate' not in kwargs:
            kwargs['impersonate'] = self.impersonate
        if 'verify' not in kwargs:
            kwargs['verify'] = False
        return self._session.get(url, **kwargs)
    
    def post(self, url, **kwargs):
        """
        Make POST request using curl_cffi with TLS fingerprinting
        Automatically applies impersonate parameter
        """
        if 'impersonate' not in kwargs:
            kwargs['impersonate'] = self.impersonate
        if 'verify' not in kwargs:
            kwargs['verify'] = False
        return self._session.post(url, **kwargs)

# Random mouse movement simulation (via timing patterns)
def simulate_mouse_movement_delay():
    """
    Simulate time for mouse movements and clicks
    Adds micro-delays that match human behavior
    """
    # Mouse movement takes 200-800ms
    time.sleep(random.uniform(0.2, 0.8))

def simulate_form_fill_delay():
    """
    Simulate time to fill a form field
    Includes thinking time + typing time
    """
    # Think (0.5-2s) + Type (1-3s)
    time.sleep(random.uniform(1.5, 5.0))

# Realistic error simulation
def should_simulate_network_jitter() -> bool:
    """
    Occasionally simulate network jitter (5% chance)
    Makes traffic patterns more realistic
    """
    return random.random() < 0.05

def get_jitter_delay() -> float:
    """Get random network jitter delay"""
    return random.uniform(0.1, 0.5)
