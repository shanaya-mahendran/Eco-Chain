"""In-app notification log and Web Push hook.

Web Push needs a VAPID key pair and a push subscription from the browser. Without
pywebpush installed (it is not a dependency) delivery is reported as not sent.
"""
from __future__ import annotations

import logging

from .config import config

log = logging.getLogger("eco.notify")

# In-process log of notifications, useful for tests and demos.
SENT: list[dict] = []


def notify(db, actor_type: str, actor_id: str, title: str, body: str, data: dict | None = None) -> None:
    item = {"actor_type": actor_type, "actor_id": actor_id, "title": title, "body": body, "data": data or {}}
    SENT.append(item)
    log.info("notify %s %s: %s", actor_type, actor_id, title)


def deliver_web_push(subscription, payload: dict) -> bool:
    """Send a Web Push message if keys and library are available. Returns True when sent."""
    if not (config.vapid_public_key and config.vapid_private_key):
        return False
    try:
        from pywebpush import webpush  # type: ignore  # optional, not in dependencies
    except Exception:  # noqa: BLE001
        log.info("web push skipped: pywebpush is not installed")
        return False
    try:
        webpush(
            subscription_info={"endpoint": subscription.endpoint,
                               "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
            data=__import__("json").dumps(payload),
            vapid_private_key=config.vapid_private_key,
            vapid_claims={"sub": config.vapid_subject},
            timeout=5,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("web push failed: %s", exc)
        return False
