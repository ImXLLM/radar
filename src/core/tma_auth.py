import hashlib
import hmac
import json
import os
import time
from typing import Dict, Any, Optional
from urllib.parse import parse_qsl

MAX_AUTH_AGE_SECONDS = 86400  # 24 hours anti-replay window


class TmaAuthError(Exception):
    """Raised when Telegram WebApp initData validation fails."""
    pass


def get_bot_token() -> str:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def validate_init_data(
    init_data_raw: str,
    bot_token: Optional[str] = None,
    max_age: int = MAX_AUTH_AGE_SECONDS,
) -> Dict[str, Any]:
    """
    Validates Telegram WebApp initData string using HMAC-SHA256.
    Specification:
      1. Parse query string into key-value pairs.
      2. Extract transmitted 'hash'.
      3. Sort remaining keys alphabetically and join with '\n' (key=value).
      4. secret_key = HMAC_SHA256(key="WebAppData", data=bot_token).
      5. calculated_hash = HMAC_SHA256(key=secret_key, data=data_check_string).
      6. Constant-time comparison: hmac.compare_digest(calculated_hash, hash).
      7. Verify auth_date is within max_age seconds.
    """
    token = bot_token or get_bot_token()
    env = os.getenv("ENV", "production").strip().lower()

    if not token:
        if env == "development":
            return {"user": {"id": 999999999, "username": "dev_commander"}, "auth_date": int(time.time())}
        raise TmaAuthError("Bot token not configured on server.")

    if not init_data_raw:
        if env == "development":
            return {"user": {"id": 999999999, "username": "dev_commander"}, "auth_date": int(time.time())}
        raise TmaAuthError("Missing X-Telegram-Init-Data header.")

    try:
        parsed_data = dict(parse_qsl(init_data_raw, keep_blank_values=True))
    except Exception as e:
        raise TmaAuthError(f"Malformed initData format: {e}")

    received_hash = parsed_data.pop("hash", None)
    if not received_hash:
        raise TmaAuthError("initData missing cryptographic hash.")

    auth_date_str = parsed_data.get("auth_date")
    if not auth_date_str:
        raise TmaAuthError("initData missing auth_date.")

    try:
        auth_date = int(auth_date_str)
        now = int(time.time())
        if (now - auth_date) > max_age:
            raise TmaAuthError("initData timestamp expired (replay attack defense).")
    except ValueError:
        raise TmaAuthError("Invalid auth_date integer.")

    # Reconstruct data_check_string
    sorted_items = sorted(parsed_data.items(), key=lambda x: x[0])
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted_items)

    secret_key = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise TmaAuthError("Cryptographic signature mismatch. Unauthorized initData payload.")

    result = dict(parsed_data)
    if "user" in result:
        try:
            result["user"] = json.loads(result["user"])
        except Exception:
            pass

    result["auth_date"] = auth_date
    return result


def generate_test_init_data(bot_token: str, user_id: int = 12345678, username: str = "testwhale") -> str:
    """Helper to generate valid HMAC-SHA256 initData string for testing."""
    auth_date = int(time.time())
    user_dict = {"id": user_id, "first_name": "Test", "username": username}
    user_json = json.dumps(user_dict, separators=(",", ":"))

    params = {
        "auth_date": str(auth_date),
        "query_id": "AAHdF6IQAAAAAN0XohASDFGH",
        "user": user_json,
    }

    sorted_items = sorted(params.items(), key=lambda x: x[0])
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted_items)

    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    params["hash"] = calc_hash
    from urllib.parse import urlencode
    return urlencode(params)
