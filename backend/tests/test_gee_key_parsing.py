"""GEE_SERVICE_ACCOUNT_KEY_JSON must work in the forms a hosting dashboard paste produces.

The first Render deploy (Dec 2026) failed with "GEE_SERVICE_ACCOUNT_KEY_JSON is not valid JSON" after the key file
was pasted into the dashboard. These tests use a throwaway RSA key made here, never the project's real key.
"""
import base64
import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.services.gee import gee_service
from app.services.gee.gee_service import parse_service_account_key

EMAIL = "probe@example-project.iam.gserviceaccount.com"


@pytest.fixture(scope="module")
def key_info():
    pem = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return {
        "type": "service_account",
        "project_id": "example-project",
        "private_key_id": "0123456789abcdef",
        "private_key": pem,
        "client_email": EMAIL,
        "client_id": "123456789",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }


def _forms(info):
    pretty = json.dumps(info, indent=2)  # the key file as Google writes it
    one_line = json.dumps(info)
    return {
        "key file as is (several lines)": pretty,
        "one line": one_line,
        "byte-order mark in front": "\ufeff" + pretty,
        "wrapped in single quotes": f"'{one_line}'",
        "wrapped in double quotes": f'"{one_line}"',
        "JSON-encoded as a string": json.dumps(one_line),
        "real line breaks inside the private key": one_line.replace("\\n", "\n"),
        "private key line breaks became spaces": one_line.replace("\\n", " "),
        "private key line breaks double-escaped": one_line.replace("\\n", "\\\\n"),
        "base64 of the key file": base64.b64encode(pretty.encode()).decode(),
    }


@pytest.mark.parametrize("form", list(_forms({"private_key": "x\ny"}).keys()))
def test_pasted_forms_give_a_usable_key(key_info, form, monkeypatch):
    raw = _forms(key_info)[form]
    info = parse_service_account_key(raw)
    assert info["client_email"] == EMAIL
    assert info["private_key"] == key_info["private_key"]

    # The whole loader builds working credentials (offline: no token is requested)
    monkeypatch.setenv("GEE_SERVICE_ACCOUNT_KEY_JSON", raw)
    monkeypatch.delenv("GEE_SERVICE_ACCOUNT_KEY_FILE", raising=False)
    credentials, source = gee_service._load_credentials()
    assert credentials.service_account_email == EMAIL
    assert EMAIL in source and "GEE_SERVICE_ACCOUNT_KEY_JSON" in source


def _error(raw):
    with pytest.raises(EnvironmentError) as caught:
        parse_service_account_key(raw)
    return str(caught.value)


def test_cut_off_paste_is_explained_without_repeating_it(key_info):
    raw = json.dumps(key_info)[:400]
    message = _error(raw)
    assert "cut off" in message and "400 characters" in message
    assert raw[-40:] not in message and "PRIVATE KEY" not in message


def test_file_path_instead_of_contents():
    assert "file path" in _error("backend/secrets/gee-service-account.json")
    assert "file path" in _error("C:\\Projects\\AgriSense\\backend\\secrets\\gee-service-account.json")


def test_wrong_json_objects():
    assert "missing client_email, private_key" in _error('{"type": "service_account"}')
    assert "'authorized_user'" in _error(json.dumps({"type": "authorized_user", "client_email": "a", "private_key": "b"}))
    assert "not a key file" in _error("[1, 2, 3]")
    assert "empty" in _error("   ")


def test_broken_private_key_is_reported_without_its_text(key_info, monkeypatch):
    broken = {**key_info, "private_key": "-----BEGIN PRIVATE KEY-----\nnot-a-key\n-----END PRIVATE KEY-----\n"}
    monkeypatch.setenv("GEE_SERVICE_ACCOUNT_KEY_JSON", json.dumps(broken))
    with pytest.raises(EnvironmentError) as caught:
        gee_service._load_credentials()
    assert "private key in it could not be read" in str(caught.value)
    assert "not-a-key" not in str(caught.value)
