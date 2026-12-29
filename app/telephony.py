"""Twilio voice calls over plain HTTPS (no SDK)."""
import base64
import hashlib
import hmac
import os
import re
from xml.sax.saxutils import escape

import httpx


def public_url() -> str:
    return (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")


PHONE_VOICES = {"female": "Polly.Kajal-Neural", "male": "Google.en-IN-Neural2-B"}


def missing() -> list[str]:
    """Names (never values) of settings still needed for phone calls."""
    need = ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER", "ADMIN_TOKEN", "ALLOWED_NUMBERS"]
    out = [k for k in need if not os.getenv(k)]
    return out if public_url() else out + ["PUBLIC_URL"]


def configured() -> bool:
    return not missing()


def may_call(number: str) -> bool:
    allowed = allowed_numbers()  # "*" lets the admin call any number that has consented
    return "*" in allowed or number in allowed


def allowed_numbers() -> set[str]:
    return {n.strip() for n in os.getenv("ALLOWED_NUMBERS", "").split(",") if n.strip()}


def valid_number(n: str) -> bool:
    return bool(re.fullmatch(r"\+[1-9]\d{7,14}", n))


def signature(url: str, params: dict[str, str], token: str) -> str:
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def twiml(text: str, call_id: str, ended: bool, voice: str = "female") -> str:
    # <Say> nested in <Gather> lets the caller interrupt, as in a real conversation
    say = f'<Say voice="{PHONE_VOICES[voice]}" language="en-IN">{escape(text)}</Say>'
    if ended:
        body = say + "<Hangup/>"
    else:
        body = (f'<Gather input="speech" language="en-IN" speechTimeout="auto" actionOnEmptyResult="true" '
                f'action="{public_url()}/twilio/gather?call_id={call_id}" method="POST">{say}</Gather>')
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'


async def dial(to: str, call_id: str) -> str:
    sid, token = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, token),
            data={"To": to, "From": os.environ["TWILIO_FROM_NUMBER"], "TimeLimit": "300",
                  "Url": f"{public_url()}/twilio/voice?call_id={call_id}",
                  "StatusCallback": f"{public_url()}/twilio/status?call_id={call_id}"})
        if r.is_error:
            raise ValueError(r.json().get("message", "Twilio rejected the call."))
        return r.json()["sid"]
