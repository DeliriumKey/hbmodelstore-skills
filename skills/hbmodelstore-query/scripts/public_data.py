"""Skill-local configuration and compatible imports of the shared client helpers."""

import json
import os
from pathlib import Path

from hbmodelstore_client.public_data import *  # noqa: F403
from hbmodelstore_client.public_data import DEFAULT_API_ORIGIN, validate_origin


def service_audience():
    configuration = Path(__file__).resolve().parents[1] / "service.json"
    if not configuration.is_file():
        return None
    audience = json.loads(configuration.read_text(encoding="utf-8")).get("audience")
    if audience not in (None, "internal", "external"):
        raise ValueError("Unknown service audience")
    return audience


def service_origin(kind="api"):
    configuration = Path(__file__).resolve().parents[1] / "service.json"
    pinned = json.loads(configuration.read_text()) if configuration.is_file() else {}
    return validate_origin(
        os.environ.get(f"HBMODELSTORE_{kind.upper()}_ORIGIN")
        or pinned.get("origin") or DEFAULT_API_ORIGIN
    )


def api_url(path):
    from hbmodelstore_client.public_data import api_url as client_api_url

    return client_api_url(path, api_origin=service_origin())
