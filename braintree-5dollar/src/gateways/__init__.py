from .base import BaseGateway, GatewayRegistry
from .braintree import BraintreeGateway

registry = GatewayRegistry()
registry.register('braintree', BraintreeGateway())

try:
    from .stripe_auth import StripeAuthGateway
    registry.register('stripe_auth', StripeAuthGateway())
except ValueError as e:
    print(f"⚠️ Stripe Auth gateway not available: {e}")
    print("💡 Set ORBIT_API_KEY and ORBIT_BEARER_TOKEN to enable Stripe Auth")

try:
    from .stripe_charge_1 import StripeCharge1Gateway
    registry.register('stripe_charge_1', StripeCharge1Gateway())
    print("✅ Stripe Charge 1$ gateway loaded successfully")
except Exception as e:
    print(f"⚠️ Stripe Charge 1$ gateway not available: {e}")

try:
    from .stripe_charge import StripeChargeGateway
    registry.register('stripe_charge', StripeChargeGateway())
    print("✅ Stripe Charge 9$ gateway loaded successfully")
except Exception as e:
    print(f"⚠️ Stripe Charge gateway not available: {e}")

try:
    from .otp import OTPGateway
    registry.register('otp', OTPGateway())
    print("✅ OTP gateway loaded successfully")
except Exception as e:
    print(f"⚠️ OTP gateway not available: {e}")

try:
    from .stripe_charge_new_1 import StripeChargeNew1Gateway
    registry.register('stripe_charge_new_1', StripeChargeNew1Gateway())
    print("✅ Stripe Charge New 1$ gateway loaded successfully")
except Exception as e:
    print(f"⚠️ Stripe Charge New 1$ gateway not available: {e}")

try:
    from .stripe_charge_ccn import StripeCCNGateway
    registry.register('stripe_charge_ccn', StripeCCNGateway())
    print("✅ Stripe Charge CCN gateway loaded successfully")
except Exception as e:
    print(f"⚠️ Stripe Charge CCN gateway not available: {e}")

try:
    from .paypal_cvv import PayPalCVVGateway
    registry.register('paypal_cvv', PayPalCVVGateway())
    print("✅ PayPal CVV 1$ gateway loaded successfully")
except Exception as e:
    print(f"⚠️ PayPal CVV 1$ gateway not available: {e}")

try:
    from .paypal_cvv_5 import PayPalCVV5Gateway
    registry.register('paypal_cvv_5', PayPalCVV5Gateway())
    print("✅ PayPal CVV 5$ gateway loaded successfully")
except Exception as e:
    print(f"⚠️ PayPal CVV 5$ gateway not available: {e}")

__all__ = ['BaseGateway', 'GatewayRegistry', 'registry']
