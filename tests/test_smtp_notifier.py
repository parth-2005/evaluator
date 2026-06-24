from __future__ import annotations

from unittest import mock

import pytest

from evaluator.notify import SmtpConfig, SmtpNotifier


def _cfg(**overrides) -> SmtpConfig:
    base = dict(
        host="smtp.gmail.com",
        port=587,
        user="alice@example.com",
        password="app-password",
        from_addr="alice@example.com",
        to_addrs=("ops@example.com",),
        use_tls=True,
    )
    base.update(overrides)
    return SmtpConfig(**base)


def test_dry_run_records_message_without_network() -> None:
    n = SmtpNotifier(config=_cfg(), dry_run=True)
    n.send("subj", "hello", "<b>hello</b>")
    assert len(n.sent) == 1
    rec = n.sent[0]
    assert rec["subject"] == "subj"
    assert rec["to"] == ["ops@example.com"]
    assert rec["dry_run"] is True
    assert rec["text"] == "hello"
    assert rec["html"] == "<b>hello</b>"


def test_send_uses_smtp_starttls_login_and_send() -> None:
    n = SmtpNotifier(config=_cfg())
    with mock.patch("smtplib.SMTP") as smtp_cls:
        smtp = smtp_cls.return_value.__enter__.return_value
        n.send("hi", "body")

    smtp_cls.assert_called_once_with("smtp.gmail.com", 587, timeout=30)
    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("alice@example.com", "app-password")
    smtp.send_message.assert_called_once()
    sent_msg = smtp.send_message.call_args[0][0]
    assert sent_msg["Subject"] == "hi"
    assert sent_msg["From"] == "alice@example.com"
    assert sent_msg["To"] == "ops@example.com"


def test_send_skips_login_when_no_credentials() -> None:
    n = SmtpNotifier(config=_cfg(user=None, password=None))
    with mock.patch("smtplib.SMTP") as smtp_cls:
        smtp = smtp_cls.return_value.__enter__.return_value
        n.send("hi", "body")
    smtp.login.assert_not_called()


def test_send_skips_starttls_when_use_tls_false() -> None:
    n = SmtpNotifier(config=_cfg(use_tls=False))
    with mock.patch("smtplib.SMTP") as smtp_cls:
        smtp = smtp_cls.return_value.__enter__.return_value
        n.send("hi", "body")
    smtp.starttls.assert_not_called()


def test_send_never_raises_on_failure() -> None:
    n = SmtpNotifier(config=_cfg())
    with mock.patch("smtplib.SMTP", side_effect=RuntimeError("boom")):
        # Must not raise — notifier failure must not crash the workflow.
        n.send("subj", "body")
    assert n.sent[-1]["sent"] is False
    assert "boom" in n.sent[-1]["error"]


def test_multiple_recipients_split_on_comma() -> None:
    # SmtpNotifier itself uses a tuple, but from_settings parses the comma form.
    n = SmtpNotifier(config=_cfg(to_addrs=("a@x", "b@x")), dry_run=True)
    n.send("s", "t")
    assert n.sent[0]["to"] == ["a@x", "b@x"]


class _FakeSettings:
    smtp_host = None
    smtp_port = 587
    smtp_user = None
    smtp_password = None
    smtp_from = None
    smtp_to = None
    smtp_use_tls = True


def test_from_settings_returns_none_when_disabled() -> None:
    assert SmtpNotifier.from_settings(_FakeSettings()) is None


def test_from_settings_builds_when_host_and_to_set() -> None:
    s = _FakeSettings()
    s.smtp_host = "smtp.gmail.com"
    s.smtp_user = "alice@example.com"
    s.smtp_to = "ops@example.com, lead@example.com"
    # smtp_password is allowed to be a str or a SecretStr-like object.
    s.smtp_password = "app-pw"
    n = SmtpNotifier.from_settings(s)
    assert n is not None
    assert n.config.host == "smtp.gmail.com"
    assert n.config.to_addrs == ("ops@example.com", "lead@example.com")
    assert n.config.from_addr == "alice@example.com"  # falls back to user
    assert n.config.password == "app-pw"


def test_from_settings_unwraps_secretstr_password() -> None:
    from pydantic import SecretStr

    s = _FakeSettings()
    s.smtp_host = "h"
    s.smtp_to = "x@y"
    s.smtp_password = SecretStr("secret-pw")
    n = SmtpNotifier.from_settings(s)
    assert n is not None
    assert n.config.password == "secret-pw"


def test_from_settings_dry_run_flag_threaded_through() -> None:
    s = _FakeSettings()
    s.smtp_host = "h"
    s.smtp_to = "x@y"
    n = SmtpNotifier.from_settings(s, dry_run=True)
    assert n is not None and n.dry_run is True
