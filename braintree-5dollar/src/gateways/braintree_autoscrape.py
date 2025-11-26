from .braintree import BraintreeGateway


class BraintreeAutoScrapeGateway(BraintreeGateway):
    """
    Braintree Auto-Scrape Gateway
    
    Identical to regular Braintree but used for automatic card checking
    from monitored Telegram channels. Results saved with 'braintree_autoscrape' tag
    for separate tracking.
    """
    
    @property
    def name(self) -> str:
        return "Braintree Auto-Scrape"
    
    @property
    def code(self) -> str:
        return "braintree_autoscrape"
    
    @property
    def description(self) -> str:
        return "Auto-scrape version - Braintree 5$ for continuous channel monitoring"
