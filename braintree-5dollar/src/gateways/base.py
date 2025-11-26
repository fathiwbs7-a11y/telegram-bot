from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

class BaseGateway(ABC):
    """
    Base class for all payment gateways
    Each gateway must implement check_card method
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Gateway display name"""
        pass
    
    @property
    @abstractmethod
    def code(self) -> str:
        """Gateway unique code identifier"""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Gateway description"""
        pass
    
    @abstractmethod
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
        Check a card against this gateway
        
        Returns:
            {
                'status': str,  # 'Approved', 'Live', 'Declined', 'CVV Error', 'Postal Code Error', 'Dead', 'Error'
                'message': str,
                'response': str,
                'bin_info': dict,
                'gateway': str
            }
        """
        pass


class GatewayRegistry:
    """
    Registry to manage all available gateways
    """
    
    def __init__(self):
        self._gateways: Dict[str, BaseGateway] = {}
    
    def register(self, code: str, gateway: BaseGateway):
        """Register a new gateway"""
        self._gateways[code] = gateway
    
    def get(self, code: str) -> Optional[BaseGateway]:
        """Get gateway by code"""
        return self._gateways.get(code)
    
    def list_all(self) -> Dict[str, BaseGateway]:
        """List all registered gateways"""
        return self._gateways.copy()
    
    def get_gateway_options(self) -> list:
        """Get list of gateway options for display"""
        return [
            {
                'code': code,
                'name': gateway.name,
                'description': gateway.description
            }
            for code, gateway in self._gateways.items()
        ]
