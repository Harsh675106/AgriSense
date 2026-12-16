import os
import json
import time
import base64
import logging
import threading
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import ee
from google.oauth2 import service_account

from app.core.config import BASE_DIR  # noqa: E402

# Explicit path: the implicit search depends on the working directory (see app/core/config.py).
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("agrisense.gee")

_GEE_GETINFO_LOCK = threading.Lock()


def log_terminal(tag: str, message: str) -> None:
    """Print formatted log message to terminal stdout and logger."""
    formatted = f"[{tag}] {message}"
    print(formatted, flush=True)
    logger.info(message)



def _is_retryable_gee_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        marker in message
        for marker in (
            "too many concurrent aggregations",
            "429",
            "rate limit",
            "resourceexhausted",
            "temporarily unavailable",
            "timed out",
            "timeout",
        )
    )


def gee_get_info(obj: Any, *, max_retries: int = 5, base_delay: float = 2.0) -> Any:
    """Run a GEE server-side fetch with retry and serialization to avoid 429 bursts."""
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with _GEE_GETINFO_LOCK:
                return obj.getInfo()
        except Exception as exc:  # noqa: BLE001 - Earth Engine raises many concrete exceptions here.
            last_error = exc
            if not _is_retryable_gee_error(exc) or attempt == max_retries:
                raise
            delay = base_delay * (2 ** attempt)
            logger.warning(
                "Earth Engine request rate-limited; retrying in %.1fs (attempt %s/%s): %s",
                delay,
                attempt + 1,
                max_retries + 1,
                exc,
            )
            time.sleep(delay)
    if last_error is not None:
        raise last_error
    raise RuntimeError("Earth Engine request failed without exception details")


# Internal status tracking
_status = {
    "initialized": False,
    "authenticated": False,
    "project_id": None,
    "auth_method": None,
    "error": None,
    "last_checked": None,
}


def _require_project_env():
    project = os.getenv("GEE_PROJECT_ID")
    if not project:
        raise EnvironmentError("GEE_PROJECT_ID missing in environment. Please set it in backend/.env")
    return project


# A service-account key file is a JSON object of about 2,300 characters whose private_key holds a PEM block.
_KEY_FIELDS = ("type", "client_email", "private_key")
_PEM_BEGIN, _PEM_END = "-----BEGIN PRIVATE KEY-----", "-----END PRIVATE KEY-----"
_KEY_VAR = "GEE_SERVICE_ACCOUNT_KEY_JSON"


def _normalize_private_key(key: str) -> str:
    """Rebuild the PEM block when a dashboard paste changed its line breaks.

    The key file stores them as \\n escapes. A paste can leave the two characters backslash + n,
    or turn them into spaces; the PEM reader needs real line breaks (64 characters per line)."""
    key = key.replace("\\n", "\n").strip()
    if _PEM_BEGIN in key and _PEM_END in key:
        body = "".join(key.split(_PEM_BEGIN, 1)[1].split(_PEM_END, 1)[0].split())
        key = "\n".join([_PEM_BEGIN, *(body[i:i + 64] for i in range(0, len(body), 64)), _PEM_END]) + "\n"
    return key


def _decode_key_text(text: str) -> Any:
    """JSON of the key from the forms a paste produces: the file as is, one line, wrapped in quotes,
    JSON-encoded as a string, or base64 of the file. strict=False accepts real line breaks inside the
    private key string. Raises the first ValueError when no form decodes."""
    attempts = [text]
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        attempts.append(text[1:-1].strip())
    if not text.startswith(("{", "'", '"')):
        try:
            attempts.append(base64.b64decode(text).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            pass
    first_error = None
    for attempt in attempts:
        try:
            value = json.loads(attempt, strict=False)
            if isinstance(value, str):
                value = json.loads(value, strict=False)
            return value
        except ValueError as exc:
            first_error = first_error or exc
    raise first_error


def _key_problem(text: str, exc: ValueError) -> str:
    """Why the value is not a key, without repeating any of it (the message reaches log and browser)."""
    where = f"{exc.msg} at line {exc.lineno}, column {exc.colno}" if isinstance(exc, json.JSONDecodeError) else "unreadable"
    if text.lower().endswith(".json") or text.startswith(("/", "./", "backend")) or text[1:3] == ":\\":
        hint = "It looks like a file path: paste the contents of the key file, not its name."
    elif len(text) < 1000:
        hint = "A key is about 2,300 characters, so the pasted value looks cut off. Paste the whole key file contents."
    else:
        hint = "Paste the whole key file contents again, or a one-line copy of it."
    return f"{_KEY_VAR} is not valid JSON ({where}; {len(text)} characters). {hint}"


def parse_service_account_key(raw: str) -> dict:
    """The service-account key in GEE_SERVICE_ACCOUNT_KEY_JSON, as a dict ready for google-auth.

    Hosting dashboards change pasted text (line breaks, quotes), and Earth Engine's own reader takes
    only strict JSON, so the first Render deploy (Dec 2026) failed with "not valid JSON". Error
    messages describe the problem but never contain the value."""
    text = (raw or "").strip().lstrip("\ufeff").strip()
    if not text:
        raise EnvironmentError(f"{_KEY_VAR} is empty. Paste the whole key file contents.")
    try:
        info = _decode_key_text(text)
    except ValueError as exc:
        raise EnvironmentError(_key_problem(text, exc)) from None
    if not isinstance(info, dict):
        raise EnvironmentError(f"{_KEY_VAR} is JSON but not a key file. Paste the whole key file contents.")
    missing = [field for field in _KEY_FIELDS if not info.get(field)]
    if missing:
        raise EnvironmentError(
            f"{_KEY_VAR} is missing {', '.join(missing)}. Paste the whole service-account key file "
            "(Google Cloud > IAM > Service accounts > Keys)."
        )
    if info["type"] != "service_account":
        raise EnvironmentError(f"{_KEY_VAR} holds a '{info['type']}' credential, not a service-account key.")
    return {**info, "private_key": _normalize_private_key(str(info["private_key"]))}


def _credentials_from_key_json(raw: str) -> tuple[Any, str]:
    info = parse_service_account_key(raw)
    try:
        # What ee.ServiceAccountCredentials does for a JSON key, minus its strict-JSON parsing
        credentials = service_account.Credentials.from_service_account_info(info, scopes=ee.oauth.SCOPES)
    except ValueError:
        raise EnvironmentError(
            f"{_KEY_VAR}: the private key in it could not be read. Paste the whole key file contents again."
        ) from None
    return credentials, f"service account {info['client_email']} ({_KEY_VAR})"


def _load_credentials() -> tuple[Any, str]:
    """Pick the Earth Engine credentials. Returns (credentials, description of the source).

    Order:
      1. GEE_SERVICE_ACCOUNT_KEY_JSON: the service-account JSON key itself (for hosts that
         take secrets as environment variables).
      2. GEE_SERVICE_ACCOUNT_KEY_FILE: path to the JSON key file (relative paths are
         resolved against backend/).
      3. Neither set: "persistent", meaning the `earthengine authenticate` sign-in saved in
         ~/.config/earthengine, or else Application Default Credentials (for example the
         service account attached to a Cloud Run service or VM).
    """
    key_json = (os.getenv("GEE_SERVICE_ACCOUNT_KEY_JSON") or "").strip()
    key_file = (os.getenv("GEE_SERVICE_ACCOUNT_KEY_FILE") or "").strip()

    if key_json:
        return _credentials_from_key_json(key_json)

    if key_file:
        path = Path(key_file)
        if not path.is_absolute():
            path = BASE_DIR / path
        if not path.is_file():
            raise EnvironmentError(f"GEE_SERVICE_ACCOUNT_KEY_FILE points to a file that does not exist: {path}")
        credentials = ee.ServiceAccountCredentials(key_file=str(path))
        email = getattr(credentials, "service_account_email", None) or "(unknown)"
        return credentials, f"service account {email} (key file {path.name})"

    return "persistent", "saved earthengine sign-in / Application Default Credentials"


def initialize_gee() -> bool:
    """Initialize Google Earth Engine using `GEE_PROJECT_ID` from .env and verify connectivity.

    Returns True on success, False on failure. Updates `get_gee_status()` state.
    """
    global _status
    if _status["initialized"]:
        return True

    try:
        project = _require_project_env()
        _status["project_id"] = project
    except EnvironmentError as e:
        _status.update({"error": str(e), "initialized": False, "authenticated": False})
        logger.error("GEE configuration error: %s", str(e))
        return False

    try:
        _status["auth_method"] = None
        credentials, auth_method = _load_credentials()
        _status["auth_method"] = auth_method
        logger.info("Initializing Earth Engine with project %s using %s", project, auth_method)
        ee.Initialize(credentials, project=project)
        # Verify server communication with a lightweight request.
        # This is wrapped to serialize and retry against GEE's transient 429s.
        _ = gee_get_info(ee.Number(1))
        _status.update({
            "initialized": True,
            "authenticated": True,
            "error": None,
            "last_checked": int(time.time())
        })
        logger.info("Earth Engine initialization and connectivity verified.")
        return True
    except Exception as e:
        _status.update({"initialized": False, "authenticated": False, "error": str(e), "last_checked": int(time.time())})
        logger.error(
            "Earth Engine initialization/connectivity failed (credentials: %s): %s",
            _status.get("auth_method") or "not loaded",
            str(e),
        )
        return False


def get_gee_status() -> dict:
    """Return a sanitized status dict for Earth Engine.

    Does not expose credentials or tokens.
    """
    global _status
    # Always include configured project id if available
    status = {
        "initialized": bool(_status.get("initialized")),
        "authenticated": bool(_status.get("authenticated")),
        "project_id": _status.get("project_id"),
        "auth_method": _status.get("auth_method"),
        "error": _status.get("error")
    }
    return status


def is_gee_ready() -> bool:
    if not _status.get("initialized"):
        return initialize_gee()
    return True
