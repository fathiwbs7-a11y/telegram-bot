import requests
import urllib.parse
import json
import os
import asyncio
import random
import tempfile
from typing import Dict, Any, Optional, Tuple
from playwright.async_api import async_playwright
from .base import BaseGateway
from .utils import validate_card_format, get_card_info, get_country_code_from_bin

# HTTP Proxy configuration from Replit Secrets (single URL)
HTTP_PROXY_URL = os.getenv('HTTP_PROXY_URL', '')

PROXY_CONFIG = {
    'http': HTTP_PROXY_URL,
    'https': HTTP_PROXY_URL
}

def get_random_proxy():
    """Return the configured proxy"""
    return PROXY_CONFIG

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPad; CPU OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:123.0) Gecko/20100101 Firefox/123.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36'
]

def get_random_user_agent():
    return random.choice(USER_AGENTS)


class OTPGateway(BaseGateway):
    """
    OTP Gateway using Orbit Mobile API with Screenshot
    Detects OTP challenge and captures screenshot
    Uses Mobile Proxy
    """
    
    @property
    def name(self) -> str:
        return "OTP"
    
    @property
    def code(self) -> str:
        return "otp"
    
    @property
    def description(self) -> str:
        return "OTP Detection via Orbit Mobile with Screenshot (Mobile Proxy)"
    
    def __init__(self):
        self.orbit_api_key = os.getenv('ORBIT_API_KEY')
        self.bearer_token = os.getenv('ORBIT_BEARER_TOKEN')
        self.stripe_public_key = os.getenv('STRIPE_PUBLIC_KEY', 'pk_live_51Of0dkCaTRJWUPJ1dGQ42XBbUZS5aMdHJqrp9ZvPGdaR7qAI4z2X1IzkXjgccT8h9jAMt2VvQnwrMpWpPcf8z8Ng00ZHXVvQVq')
        self.plan_id = 726
        
        if not self.orbit_api_key or not self.bearer_token:
            raise ValueError("ORBIT_API_KEY and ORBIT_BEARER_TOKEN must be set in environment")
    
    async def check_card(
        self,
        card_number: str,
        exp_month: str,
        exp_year: str,
        cvv: str,
        user_id: int,
        turbo_mode: bool = False,
        retry_count: int = 0,
        max_retries: int = 3
    ) -> Dict[str, Any]:
        """
        Check card using OTP detection flow
        """
        print("\n" + "=" * 60)
        print("🔐 OTP GATEWAY - SCREENSHOT MODE")
        print("=" * 60)
        
        is_valid, validation_message = validate_card_format(card_number, exp_month, exp_year, cvv)
        
        if not is_valid:
            print(f"❌ VALIDATION FAILED: {validation_message}")
            card_info = get_card_info(card_number)
            
            status = "Dead" if validation_message == "Card expired" else "Validation Failed"
            response_msg = "Card expired ❌" if validation_message == "Card expired" else validation_message
            
            return {
                'status': status,
                'message': response_msg,
                'response': response_msg,
                'bin_info': card_info,
                'gateway': self.code
            }
        
        card_info = get_card_info(card_number)
        country_code = get_country_code_from_bin(card_number)
        
        print(f"🌍 Card Country: {card_info.get('country', 'Unknown')} ({country_code})")
        print(f"💳 Card Brand: {card_info.get('brand', 'Unknown')}")
        print("=" * 60)
        
        try:
            year_str = exp_year if len(exp_year) == 4 else f"20{exp_year}"
            
            payment_intent_id, client_secret = await self._create_payment_intent()
            
            if not payment_intent_id or not client_secret:
                return {
                    'status': 'Error',
                    'message': 'Failed to create payment intent',
                    'response': 'Failed to create payment intent',
                    'bin_info': card_info,
                    'gateway': self.code
                }
            
            print(f"✅ Payment Intent Created: {payment_intent_id}")
            
            confirm_result = await self._confirm_payment(
                payment_intent_id,
                client_secret,
                card_number,
                exp_month,
                year_str,
                cvv,
                country_code
            )
            
            if confirm_result.get('status') == 'Declined':
                return confirm_result
            
            three_d_secure_source = confirm_result.get('three_d_secure_2_source')
            
            if not three_d_secure_source:
                return {
                    'status': 'Error',
                    'message': 'Failed to get 3DS source',
                    'response': 'Failed to get 3DS source',
                    'bin_info': card_info,
                    'gateway': self.code
                }
            
            print(f"✅ 3DS Source: {three_d_secure_source}")
            
            auth_result = await self._authenticate_3ds2(three_d_secure_source)
            
            if auth_result.get('status') == 'Declined':
                return auth_result
            
            acs_url = auth_result.get('acsURL')
            creq = auth_result.get('creq')
            
            if not acs_url or not creq:
                return {
                    'status': 'Error',
                    'message': 'Failed to get ACS URL',
                    'response': 'Failed to get ACS URL',
                    'bin_info': card_info,
                    'gateway': self.code
                }
            
            print(f"✅ ACS URL: {acs_url}")
            print(f"📸 Capturing OTP screenshot...")
            
            screenshot_path, otp_detected = await self._capture_otp_screenshot(acs_url, creq)
            
            if screenshot_path and otp_detected:
                return {
                    'status': 'OTP ✅',
                    'message': 'OTP Required',
                    'response': 'OTP Challenge Detected',
                    'bin_info': card_info,
                    'gateway': self.code,
                    'screenshot': screenshot_path
                }
            elif screenshot_path:
                return {
                    'status': 'LIVE ✅',
                    'message': '3DS Challenge',
                    'response': '3D Secure Authentication Required',
                    'bin_info': card_info,
                    'gateway': self.code,
                    'screenshot': screenshot_path
                }
            else:
                return {
                    'status': 'Error',
                    'message': 'Failed to capture screenshot',
                    'response': 'Screenshot capture failed',
                    'bin_info': card_info,
                    'gateway': self.code
                }
                
        except Exception as e:
            print(f"❌ OTP Gateway Error: {e}")
            import traceback
            traceback.print_exc()
            
            return {
                'status': 'Error',
                'message': f'Gateway error: {str(e)}',
                'response': str(e),
                'bin_info': card_info,
                'gateway': self.code
            }
    
    async def _create_payment_intent(self) -> Tuple[Optional[str], Optional[str]]:
        """Create payment intent on Orbit Mobile"""
        try:
            url = "https://be.orbitmobile.com/payment/create/intent"
            headers = {
                'host': 'be.orbitmobile.com',
                'accept': 'application/json',
                'accept-language': 'en',
                'apikey': self.orbit_api_key,
                'app-version': '1.2',
                'authorization': f'Bearer {self.bearer_token}',
                'companycode': 'Web',
                'content-type': 'application/json',
                'operatingsystem': 'web',
                'origin': 'https://orbitmobile.com',
                'referer': 'https://orbitmobile.com/',
                'user-agent': get_random_user_agent()
            }
            
            data = {
                "planId": self.plan_id,
                "currency": "usd"
            }
            
            print(f"🔄 Creating payment intent...")
            
            response = await asyncio.to_thread(
                requests.post,
                url,
                headers=headers,
                json=data,
                proxies=get_random_proxy(),
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                payment_intent_id = result.get('paymentIntentId')
                client_secret = result.get('clientSecret')
                
                return payment_intent_id, client_secret
            else:
                print(f"❌ Create intent failed: {response.status_code}")
                print(f"Response: {response.text}")
                return None, None
                
        except Exception as e:
            print(f"❌ Create payment intent error: {e}")
            return None, None
    
    async def _confirm_payment(
        self,
        payment_intent_id: str,
        client_secret: str,
        card_number: str,
        exp_month: str,
        exp_year: str,
        cvv: str,
        country_code: str
    ) -> Dict[str, Any]:
        """Confirm payment with Stripe"""
        try:
            url = f"https://api.stripe.com/v1/payment_intents/{payment_intent_id}/confirm"
            
            data_dict = {
                'return_url': 'https://orbitmobile.com/process-payment',
                'payment_method_data[type]': 'card',
                'payment_method_data[card][number]': card_number,
                'payment_method_data[card][cvc]': cvv,
                'payment_method_data[card][exp_year]': exp_year,
                'payment_method_data[card][exp_month]': exp_month,
                'payment_method_data[allow_redisplay]': 'unspecified',
                'payment_method_data[billing_details][address][country]': country_code,
                'payment_method_data[payment_user_agent]': 'stripe.js/90ba9e8cd5; stripe-js-v3/90ba9e8cd5; split-card-element',
                'payment_method_data[referrer]': 'https://orbitmobile.com',
                'payment_method_data[time_on_page]': '51623',
                'expected_payment_method_type': 'card',
                'use_stripe_sdk': 'true',
                'key': self.stripe_public_key,
                'client_secret': client_secret
            }
            
            data = urllib.parse.urlencode(data_dict)
            
            headers = {
                'User-Agent': get_random_user_agent(),
                'Pragma': 'no-cache',
                'Accept': '*/*',
                'Content-Type': 'application/x-www-form-urlencoded'
            }
            
            print(f"🔄 Confirming payment...")
            
            response = await asyncio.to_thread(
                requests.post,
                url,
                headers=headers,
                data=data,
                proxies=get_random_proxy(),
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                
                error = result.get('error')
                if error:
                    error_code = error.get('code', '')
                    error_message = error.get('message', '')
                    print(f"❌ Payment error: {error_code} - {error_message}")
                    
                    card_info = get_card_info(card_number)
                    return {
                        'status': 'Declined',
                        'message': error_message,
                        'response': error_code,
                        'bin_info': card_info,
                        'gateway': self.code
                    }
                
                next_action = result.get('next_action', {})
                use_stripe_sdk = next_action.get('use_stripe_sdk', {})
                three_d_secure_2_source = use_stripe_sdk.get('three_d_secure_2_source')
                
                return {
                    'status': 'Success',
                    'three_d_secure_2_source': three_d_secure_2_source
                }
            else:
                print(f"❌ Confirm payment failed: {response.status_code}")
                print(f"Response body: {response.text}")
                
                try:
                    error_data = response.json()
                    error = error_data.get('error', {})
                    error_code = error.get('code', 'unknown_error')
                    error_message = error.get('message', f'HTTP {response.status_code}')
                    print(f"❌ Stripe error: {error_code} - {error_message}")
                except:
                    error_code = f'HTTP_{response.status_code}'
                    error_message = response.text[:200]
                
                card_info = get_card_info(card_number)
                return {
                    'status': 'Declined',
                    'message': error_message,
                    'response': error_code,
                    'bin_info': card_info,
                    'gateway': self.code
                }
                
        except Exception as e:
            print(f"❌ Confirm payment error: {e}")
            card_info = get_card_info(card_number)
            return {
                'status': 'Declined',
                'message': str(e),
                'response': str(e),
                'bin_info': card_info,
                'gateway': self.code
            }
    
    async def _authenticate_3ds2(self, three_d_secure_2_source: str) -> Dict[str, Any]:
        """Authenticate with 3DS2"""
        try:
            url = "https://api.stripe.com/v1/3ds2/authenticate"
            
            browser_data = {
                "fingerprintAttempted": False,
                "fingerprintData": None,
                "challengeWindowSize": None,
                "threeDSCompInd": "Y",
                "browserJavaEnabled": False,
                "browserJavascriptEnabled": True,
                "browserLanguage": "en-US",
                "browserColorDepth": "24",
                "browserScreenHeight": "1440",
                "browserScreenWidth": "2560",
                "browserTZ": "-180",
                "browserUserAgent": get_random_user_agent()
            }
            
            data = {
                'source': three_d_secure_2_source,
                'browser': json.dumps(browser_data),
                'one_click_authn_device_support[hosted]': 'false',
                'one_click_authn_device_support[same_origin_frame]': 'false',
                'one_click_authn_device_support[spc_eligible]': 'false',
                'one_click_authn_device_support[webauthn_eligible]': 'false',
                'one_click_authn_device_support[publickey_credentials_get_allowed]': 'true',
                'key': self.stripe_public_key
            }
            
            headers = {
                'User-Agent': get_random_user_agent(),
                'Content-Type': 'application/x-www-form-urlencoded',
                'Accept': '*/*'
            }
            
            print(f"🔄 Authenticating 3DS2...")
            
            response = await asyncio.to_thread(
                requests.post,
                url,
                headers=headers,
                data=data,
                proxies=get_random_proxy(),
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                
                state = result.get('state')
                
                # Extract from ares object
                ares = result.get('ares', {})
                acs_url = ares.get('acsURL')
                
                # CREQ is at root level
                creq = result.get('creq')
                
                print(f"✅ 3DS2 State: {state}")
                print(f"🔗 ACS URL: {acs_url}")
                print(f"📝 CREQ: {creq[:50] if creq else 'None'}...")
                
                return {
                    'status': 'Success',
                    'state': state,
                    'acsURL': acs_url,
                    'creq': creq
                }
            else:
                print(f"❌ 3DS2 auth failed: {response.status_code}")
                return {
                    'status': 'Declined',
                    'message': f'HTTP {response.status_code}'
                }
                
        except Exception as e:
            print(f"❌ 3DS2 auth error: {e}")
            return {
                'status': 'Declined',
                'message': str(e)
            }
    
    async def _capture_otp_screenshot(self, acs_url: str, creq: str) -> Tuple[Optional[str], bool]:
        """
        Capture screenshot of OTP challenge page
        Returns (screenshot_path, otp_detected)
        """
        try:
            print(f"🎬 Launching Playwright browser...")
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        '--no-sandbox',
                        '--disable-setuid-sandbox',
                        '--disable-dev-shm-usage',
                        '--disable-blink-features=AutomationControlled',
                        '--disable-gpu'
                    ]
                )
                
                context = await browser.new_context(
                    user_agent=get_random_user_agent(),
                    viewport={'width': 1280, 'height': 720},
                    ignore_https_errors=True
                )
                
                page = await context.new_page()
                
                print(f"🌐 Submitting CREQ to ACS URL...")
                
                # POST the CREQ data directly
                try:
                    await page.goto(
                        acs_url,
                        wait_until='domcontentloaded',
                        timeout=30000
                    )
                except Exception as nav_error:
                    print(f"⚠️ Navigation warning: {nav_error}")
                
                # Set form content and submit
                try:
                    await page.evaluate(f'''
                        const form = document.createElement('form');
                        form.method = 'POST';
                        form.action = '{acs_url}';
                        
                        const input = document.createElement('input');
                        input.type = 'hidden';
                        input.name = 'creq';
                        input.value = `{creq}`;
                        
                        form.appendChild(input);
                        document.body.appendChild(form);
                        form.submit();
                    ''')
                    
                    # Wait for navigation after form submit
                    await page.wait_for_load_state('domcontentloaded', timeout=30000)
                except Exception as form_error:
                    print(f"⚠️ Form submit warning: {form_error}")
                
                # Wait a bit for OTP form to render
                await asyncio.sleep(2)
                
                content = await page.content()
                
                otp_detected = (
                    'otp' in content.lower() or
                    'code' in content.lower() or
                    'verify' in content.lower() or
                    'approve' in content.lower() or
                    'authentication' in content.lower() or
                    'input' in content.lower()
                )
                
                # Hide website names/domains from page content
                print(f"🎨 Hiding website names from content...")
                await page.evaluate('''
                    // Simple approach: find and replace text content
                    function hideWebsiteNames() {
                        const websitePatterns = [
                            /www_orbitmobile_com/gi,
                            /orbitmobile\\.com/gi,
                            /orbitmobile/gi,
                            /orbit mobile/gi,
                        ];
                        
                        // Get all elements
                        const allElements = document.querySelectorAll('*');
                        
                        allElements.forEach(el => {
                            // Skip script and style elements
                            if (el.tagName === 'SCRIPT' || el.tagName === 'STYLE') {
                                return;
                            }
                            
                            // Process text nodes only (elements with no children or only text)
                            if (el.childNodes.length > 0) {
                                el.childNodes.forEach(node => {
                                    if (node.nodeType === 3) { // Text node
                                        let text = node.textContent;
                                        websitePatterns.forEach(pattern => {
                                            text = text.replace(pattern, '***');
                                        });
                                        node.textContent = text;
                                    }
                                });
                            }
                        });
                    }
                    
                    hideWebsiteNames();
                ''')
                
                # Take full page screenshot (website name already hidden above)
                print(f"📸 Taking full page screenshot...")
                
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.png')
                screenshot_path = temp_file.name
                temp_file.close()
                
                await page.screenshot(path=screenshot_path, full_page=True)
                
                print(f"✅ Screenshot saved: {screenshot_path}")
                print(f"🔍 OTP Detected: {otp_detected}")
                
                await browser.close()
                
                return screenshot_path, otp_detected
                
        except Exception as e:
            print(f"❌ Screenshot error: {e}")
            import traceback
            traceback.print_exc()
            return None, False
