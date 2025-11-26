import asyncio
from typing import Dict, Any
from .base import BaseGateway
from .utils import validate_card_format, get_card_info


class BraintreeGateway(BaseGateway):
    """
    Braintree Gateway (Blurb.com) - Original implementation
    Uses proxy, checks against Blurb.com's Braintree integration
    """
    
    @property
    def name(self) -> str:
        return "Braintree 5$"
    
    @property
    def code(self) -> str:
        return "braintree"
    
    @property
    def description(self) -> str:
        return "Blurb.com Braintree gateway with $4.99 PDF products"
    
    async def check_card(
        self,
        card_number: str,
        exp_month: str,
        exp_year: str,
        cvv: str,
        user_id: int,
        turbo_mode: bool = False
    ) -> Dict[str, Any]:
        """
        Check card using Braintree (Blurb.com) flow
        Wraps the existing visit_website function from main.py
        """
        print("\n" + "=" * 60)
        print("🚀 BRAINTREE 5$ GATEWAY")
        print("=" * 60)
        
        is_valid, validation_message = validate_card_format(card_number, exp_month, exp_year, cvv)
        
        if not is_valid:
            print(f"❌ VALIDATION FAILED: {validation_message}")
            card_info = get_card_info(card_number)
            
            # If card is expired, mark as Dead instead of Validation Failed
            status = "Dead" if validation_message == "Card expired" else "Validation Failed"
            response_msg = "Card expired ❌" if validation_message == "Card expired" else validation_message
            
            return {
                'status': status,
                'message': response_msg,
                'response': response_msg,
                'bin_info': card_info,
                'gateway': self.code
            }
        
        from main import visit_website
        
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: visit_website(card_number, exp_month, exp_year, cvv, user_id, 0, 3, self.code)
        )
        
        card_info = get_card_info(card_number)
        
        # Handle tuple (status, message) or string (status only) return
        if isinstance(result, tuple) and len(result) == 2:
            status, message = result
        elif isinstance(result, str):
            status = result
            message = result  # Fallback to status if no message
        else:
            status = "Error"
            message = "Unexpected response from Braintree"
        
        return {
            'status': status,
            'message': message,
            'response': message,
            'result': status,
            'bin_info': card_info,
            'gateway': self.code
        }
