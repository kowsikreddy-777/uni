"""PayU payment gateway integration — SOW: Razorpay / PayU."""
import hashlib
import httpx
from app.core.config import settings
from app.core.logging import logger


class PayUClient:
    PROD_URL = "https://secure.payu.in/_payment"
    TEST_URL = "https://test.payu.in/_payment"

    def __init__(self):
        self.merchant_key = getattr(settings, "PAYU_MERCHANT_KEY", "")
        self.merchant_salt = getattr(settings, "PAYU_MERCHANT_SALT", "")
        self.is_test = not bool(self.merchant_key)

    def _generate_hash(self, txnid: str, amount: str, productinfo: str, firstname: str, email: str) -> str:
        hash_str = f"{self.merchant_key}|{txnid}|{amount}|{productinfo}|{firstname}|{email}|||||||||||{self.merchant_salt}"
        return hashlib.sha512(hash_str.encode()).hexdigest()

    def create_payment_form_data(self, txnid: str, amount: float, productinfo: str,
                                  firstname: str, email: str, phone: str,
                                  success_url: str, failure_url: str) -> dict:
        """Generate PayU payment form data (POST to PayU URL)."""
        if not self.merchant_key:
            logger.warning("[PAYU MOCK] create_payment_form_data for txn %s", txnid)
            return {
                "mock": True,
                "payment_url": self.TEST_URL,
                "txnid": txnid,
                "amount": str(amount),
            }

        amount_str = f"{amount:.2f}"
        hash_val = self._generate_hash(txnid, amount_str, productinfo, firstname, email)
        return {
            "key": self.merchant_key,
            "txnid": txnid,
            "amount": amount_str,
            "productinfo": productinfo,
            "firstname": firstname,
            "email": email,
            "phone": phone,
            "surl": success_url,
            "furl": failure_url,
            "hash": hash_val,
            "payment_url": self.PROD_URL if not self.is_test else self.TEST_URL,
        }

    def verify_response_hash(self, response: dict) -> bool:
        """Verify PayU response hash for webhook/callback."""
        if not self.merchant_salt:
            return True  # mock mode

        status = response.get("status", "")
        hash_str = (
            f"{self.merchant_salt}|{status}|||||||||||"
            f"{response.get('email', '')}|{response.get('firstname', '')}|"
            f"{response.get('productinfo', '')}|{response.get('amount', '')}|"
            f"{response.get('txnid', '')}|{self.merchant_key}"
        )
        expected = hashlib.sha512(hash_str.encode()).hexdigest()
        return expected == response.get("hash", "")
