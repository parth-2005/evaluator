"""SMTP client. Stdlib `smtplib` only — no extra deps.

Construct via `SmtpNotifier.from_settings(...)` for the production path; tests
build with `dry_run=True` so they record the message instead of sending."""

from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    user: str | None
    password: str | None
    from_addr: str
    to_addrs: tuple[str, ...]
    use_tls: bool = True


@dataclass
class SmtpNotifier:
    """Sends formatted emails. Construction is cheap; the connection is
    opened per-`send()` so a long-running process doesn't hold a socket."""

    config: SmtpConfig
    dry_run: bool = False
    sent: list[dict] = field(default_factory=list)

    @classmethod
    def from_settings(cls, settings: Any, *, dry_run: bool = False) -> SmtpNotifier | None:
        """Build from a `Settings` instance. Returns `None` (notifier
        disabled) when required fields are missing — caller code should
        check for that."""
        host = getattr(settings, "smtp_host", None)
        to_raw = getattr(settings, "smtp_to", None)
        if not host or not to_raw:
            return None

        to_addrs = tuple(x.strip() for x in str(to_raw).split(",") if x.strip())
        if not to_addrs:
            return None

        password = getattr(settings, "smtp_password", None)
        if password is not None and hasattr(password, "get_secret_value"):
            password = password.get_secret_value()

        user = getattr(settings, "smtp_user", None)
        from_addr = getattr(settings, "smtp_from", None) or user or "evaluator@localhost"

        return cls(
            config=SmtpConfig(
                host=host,
                port=int(getattr(settings, "smtp_port", 587)),
                user=user,
                password=password,
                from_addr=from_addr,
                to_addrs=to_addrs,
                use_tls=bool(getattr(settings, "smtp_use_tls", True)),
            ),
            dry_run=dry_run,
        )

    def send(
        self,
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> None:
        """Send one message. Never raises — failures are logged so a broken
        notifier can't crash the workflow it's monitoring."""
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.config.from_addr
        msg["To"] = ", ".join(self.config.to_addrs)
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")

        record = {
            "subject": subject,
            "to": list(self.config.to_addrs),
            "text_chars": len(text_body),
            "html_chars": len(html_body or ""),
        }

        if self.dry_run:
            record["sent"] = False
            record["dry_run"] = True
            record["text"] = text_body
            record["html"] = html_body
            self.sent.append(record)
            log.info("smtp dry-run: %s", subject)
            return

        try:
            with smtplib.SMTP(self.config.host, self.config.port, timeout=30) as s:
                if self.config.use_tls:
                    s.starttls(context=ssl.create_default_context())
                if self.config.user and self.config.password:
                    s.login(self.config.user, self.config.password)
                s.send_message(msg)
            record["sent"] = True
            self.sent.append(record)
            log.info("smtp sent: %s", subject)
        except Exception as e:
            record["sent"] = False
            record["error"] = repr(e)
            self.sent.append(record)
            log.exception("smtp failed: %s", subject)
