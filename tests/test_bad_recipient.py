# SPDX-License-Identifier: GPL-3.0-only

"""Regression tests for issue #7: a rejected recipient is not an outage."""

import json
from unittest.mock import MagicMock

import pytest
from relaysms_adapter_sdk import Account, InvalidParamsError, Message, SendRequest
from relaysms_adapter_sdk.paths import CONFIG_DIR_ENV, STATE_DIR_ENV
from test_adapter import PHONE

from relaysms_mail_pnba_adapter import RelaySMSMailAdapter
from relaysms_mail_pnba_adapter.httpclient import HTTPError
from relaysms_mail_pnba_adapter.simplelogin import (
    SimpleLoginBadRequestError,
    SimpleLoginClient,
    SMTPConfig,
)


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    """Same isolated adapter as test_adapter.py, local so this file stands alone."""
    monkeypatch.setenv(CONFIG_DIR_ENV, str(tmp_path))
    monkeypatch.setenv(STATE_DIR_ENV, str(tmp_path / "state"))
    (tmp_path / "credentials.json").write_text(
        json.dumps(
            {
                "SL_PRIMARY_EMAIL": "box@relaysms.me",
                "SL_PRIMARY_DOMAIN": "relaysms.me",
                "SL_API_KEY": "k",
                "SMTP_HOST": "smtp.example",
                "SMTP_PORT": "587",
                "SMTP_USERNAME": "u",
                "SMTP_PASSWORD": "p",
                "SMTP_USE_TLS": "true",
                "RANDOM_ALIAS_POOL_SIZE": 15,
            }
        ),
        encoding="utf-8",
    )
    instance = RelaySMSMailAdapter()
    instance.client = MagicMock()
    instance.authy = MagicMock()
    instance.client.fetch_aliases.return_value = [
        {"id": 7, "email": "237600000000@relaysms.me", "enabled": True}
    ]
    instance.client.fetch_mailbox_by_email.return_value = {"id": 1}
    return instance


def _client():
    client = SimpleLoginClient(
        api_key="k",
        smtp=SMTPConfig(
            host="smtp.example",
            port=587,
            username="u",
            password="p",
            use_tls=True,
        ),
    )
    client._http.post = MagicMock(side_effect=HTTPError("invalid recipient", 400))
    return client


def test_bad_recipient_keeps_its_status_code():
    with pytest.raises(SimpleLoginBadRequestError) as raised:
        _client().get_or_create_contact(7, "not-an-email")

    assert raised.value.status_code == 400
    assert "invalid recipient" in str(raised.value)


def test_other_client_errors_are_still_plain_simplelogin_errors():
    client = _client()
    client._http.post.side_effect = HTTPError("service unavailable", 503)

    with pytest.raises(Exception) as raised:
        client.get_or_create_contact(7, "user@example.com")

    assert type(raised.value).__name__ == "SimpleLoginError"


def test_send_reports_a_bad_recipient_as_invalid_params(adapter):
    adapter.client.send_email.side_effect = SimpleLoginBadRequestError(
        "invalid recipient", 400
    )
    request = SendRequest(
        Message(body="b", recipient="bad@example.com", subject="s", attachments=()),
        Account(PHONE),
    )

    with pytest.raises(InvalidParamsError, match="invalid recipient"):
        adapter.send_message(request)
