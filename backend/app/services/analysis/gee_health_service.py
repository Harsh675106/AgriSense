import logging
import os

import ee
from dotenv import load_dotenv

from app.services.gee.gee_service import gee_get_info, get_gee_status, initialize_gee

from app.core.config import BASE_DIR  # noqa: E402

# Explicit path: the implicit search depends on the working directory (see app/core/config.py).
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("agrisense.gee.health")


class GEEHealthError(RuntimeError):
    pass


def verify_gee_authentication() -> dict:
    project_id = os.getenv("GEE_PROJECT_ID")
    if not project_id:
        raise GEEHealthError("GEE_PROJECT_ID is missing from the backend environment. Configure backend/.env before analysis.")

    # Initialize Earth Engine once per process (shared with the rest of the app) instead of
    # calling ee.Initialize() on every analysis: re-initializing resets EE's global client
    # state while other analyses may be using it from worker threads.
    if not initialize_gee():
        error = get_gee_status().get("error") or "unknown error"
        raise GEEHealthError(f"GEE authentication failed: {error}")

    try:
        value = gee_get_info(ee.Number(1))
    except Exception as exc:  # noqa: BLE001
        logger.exception("GEE authentication failed for project %s", project_id)
        raise GEEHealthError(f"GEE authentication failed: {exc}") from exc

    if value != 1:
        raise GEEHealthError("GEE test request returned an unexpected result.")

    return {
        "status": "ready",
        "project_id": project_id,
        "authentication_check": "passed",
    }
