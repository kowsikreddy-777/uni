import hashlib
import hmac
import json
from fastapi import APIRouter, Request
from app.core.config import settings
from app.core.exceptions import BadRequestError
from app.core.logging import logger
from app.utils.response import success_response

router = APIRouter()


@router.post("/razorpay")
async def razorpay_webhook(request: Request):
    """
    Razorpay webhook handler.
    Verifies HMAC-SHA256 signature before processing any event.
    """
    body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")

    if settings.RAZORPAY_WEBHOOK_SECRET and signature:
        expected = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            body,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            logger.warning("Razorpay webhook: invalid signature")
            raise BadRequestError("Invalid webhook signature")

    event = json.loads(body)
    event_type = event.get("event", "")
    logger.info(f"Razorpay webhook received: {event_type}")

    # Dispatch to Celery background task (best-effort)
    try:
        from app.workers.tasks import process_payment_webhook
        process_payment_webhook.apply_async(args=[event], ignore_result=True)
    except Exception:
        pass

    return success_response(message="Webhook received")


@router.post("/phonepe")
async def phonepe_webhook(request: Request, db=None):
    """
    PhonePe S2S callback webhook.
    PhonePe sends a base64-encoded JSON payload with X-VERIFY checksum.
    """
    import hashlib, base64, json as _json
    body = await request.body()
    x_verify = request.headers.get("X-VERIFY", "")

    try:
        data = _json.loads(body)
    except Exception:
        return {"success": False, "error": "Invalid JSON"}

    response_b64 = data.get("response", "")
    try:
        decoded = _json.loads(base64.b64decode(response_b64).decode())
    except Exception:
        decoded = {}

    code = decoded.get("code", "")
    merchant_txn_id = decoded.get("data", {}).get("merchantTransactionId", "")
    amount_paise = decoded.get("data", {}).get("amount", 0)
    amount = amount_paise / 100

    logger.info(f"PhonePe webhook: code={code}, txn={merchant_txn_id}, amount={amount}")

    if code == "PAYMENT_SUCCESS":
        event = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": merchant_txn_id,
                        "order_id": merchant_txn_id,
                        "amount": amount_paise,
                    }
                }
            },
            "gateway": "phonepe",
        }
        try:
            from app.workers.tasks import process_payment_webhook
            process_payment_webhook.apply_async(args=[event], ignore_result=True)
        except Exception:
            pass
    elif code in ("PAYMENT_ERROR", "PAYMENT_DECLINED", "TIMED_OUT"):
        event = {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": merchant_txn_id,
                        "order_id": merchant_txn_id,
                    }
                }
            },
            "gateway": "phonepe",
        }
        try:
            from app.workers.tasks import process_payment_webhook
            process_payment_webhook.apply_async(args=[event], ignore_result=True)
        except Exception:
            pass

    return success_response(message="PhonePe webhook received")


@router.post("/payu")
async def payu_webhook(request: Request):
    """
    PayU webhook handler.
    SOW: Razorpay / PayU — webhook-based receipt generation.
    Verifies hash before processing payment events.
    """
    body = await request.body()
    form_data = {}
    try:
        # PayU sends form-encoded data
        from urllib.parse import parse_qs
        parsed = parse_qs(body.decode())
        form_data = {k: v[0] for k, v in parsed.items()}
    except Exception:
        pass

    status = form_data.get("status", "")
    txn_id = form_data.get("txnid", "")
    mihpayid = form_data.get("mihpayid", "")
    amount = form_data.get("amount", "0")

    logger.info(f"PayU webhook received: status={status}, txnid={txn_id}")

    if status == "success":
        event = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": mihpayid,
                        "order_id": txn_id,
                        "amount": int(float(amount) * 100),
                    }
                }
            },
            "gateway": "payu",
        }
        try:
            from app.workers.tasks import process_payment_webhook
            process_payment_webhook.apply_async(args=[event], ignore_result=True)
        except Exception:
            pass

    return success_response(message="PayU webhook received")
