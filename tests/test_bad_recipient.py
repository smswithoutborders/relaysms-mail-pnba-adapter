# SPDX-License-Identifier: GPL-3.0-only

"""Regression tests for issue #7: a rejected recipient is not an outage."""

from unittest.mock import MagicMock

import pytest
from relaysms_adapter_sdk import Account, InvalidParamsError, SendRequest

from relaysms_mail_pnba_adapter.httpclient import HTTPError
from relaysms_mail_pnba_adapter.simplelogin import (
    SimpleLoginBadRequestError,
    SimpleLoginClient,
    SMTPConfig,
)
from test_adapter import PHONE, adapter  # noqa: F401 - pytest fixture defined there


def _client():
    client = SimpleLoginClient(
        api_key="k",
        smtp=SMTPConfig(
            host="smtp.example",
            port="587",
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
    adapter.client.get_or_create_contact.side_effect = SimpleLoginBadRequestError(
        "invalid recipient", 400
    )

    with pytest.raises(InvalidParamsError, match="invalid recipient"):
        adapter.send(SendRequest(Account(PHONE), "hello"))
