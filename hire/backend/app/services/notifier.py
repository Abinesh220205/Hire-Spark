"""Notification persistence + WebSocket fan-out."""
import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket
from sqlalchemy.orm import Session

from ..models import Notification, User
from . import prefs
from .emailer import send_email


class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.active[user_id].add(ws)

    def disconnect(self, user_id: int, ws: WebSocket) -> None:
        self.active[user_id].discard(ws)
        if not self.active[user_id]:
            self.active.pop(user_id, None)

    async def send(self, user_id: int, payload: dict) -> None:
        for ws in list(self.active.get(user_id, [])):
            try:
                await ws.send_text(json.dumps(payload, default=str))
            except Exception:
                self.disconnect(user_id, ws)


manager = ConnectionManager()


def _push(user_id: int, payload: dict) -> None:
    """Fire-and-forget push from sync code paths."""
    if user_id not in manager.active:
        return
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(manager.send(user_id, payload))
    except RuntimeError:
        pass  # called from a worker thread; the client will pick it up via REST


def notify(db: Session, user_id: int, kind: str, title: str, body: str | None = None, email: bool = False, link: str | None = None) -> Notification | None:
    """Create an in-app notification (honouring the user's preferences). `link` is the app route opened when it is clicked."""
    u = db.get(User, user_id)
    if u is None or not u.is_active:
        return None
    if not prefs.wants_inapp(u.settings, kind):
        return None
    link = link or prefs.DEFAULT_LINK.get(kind)
    n = Notification(user_id=user_id, kind=kind, title=title, body=body, link=link)
    db.add(n)
    db.flush()
    if email and prefs.wants_email(u.settings, kind):
        send_email(u.email, f"Hire Spark: {title}", f"Hi {u.full_name},\n\n{body or title}\n\n- Hire Spark")
    _push(user_id, {"type": "notification", "id": n.id, "kind": kind, "title": title, "body": body, "link": link})
    return n
