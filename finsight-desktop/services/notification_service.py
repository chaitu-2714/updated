import logging

from database.connection import get_db
from database.models import Notification

logger = logging.getLogger(__name__)


class NotificationService:
    """In-app notification inbox (bell icon in the navbar)."""

    @staticmethod
    def push(kind: str, title: str, message: str = "", user_id: int | None = None) -> int | None:
        try:
            with get_db() as db:
                row = Notification(
                    user_id=user_id, kind=kind, title=title[:200], message=(message or "")[:2000], is_read=False
                )
                db.add(row)
                db.commit()
                return row.id
        except Exception as exc:  # noqa: BLE001 - never break trading for a notification
            logger.warning("Could not store notification: %s", exc)
            return None

    @staticmethod
    def recent(user_id: int | None = None, limit: int = 50) -> list:
        with get_db() as db:
            query = db.query(Notification)
            if user_id:
                query = query.filter((Notification.user_id == user_id) | (Notification.user_id.is_(None)))
            else:
                query = query.filter(Notification.user_id.is_(None))
            rows = query.order_by(Notification.created_at.desc()).limit(limit).all()
            return [
                {
                    "id": r.id,
                    "kind": r.kind,
                    "title": r.title,
                    "message": r.message or "",
                    "is_read": bool(r.is_read),
                    "created_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S") if r.created_at else "",
                }
                for r in rows
            ]

    @staticmethod
    def unread_count(user_id: int | None = None) -> int:
        with get_db() as db:
            query = db.query(Notification).filter(Notification.is_read.is_(False))
            if user_id:
                query = query.filter((Notification.user_id == user_id) | (Notification.user_id.is_(None)))
            else:
                query = query.filter(Notification.user_id.is_(None))
            return query.count()

    @staticmethod
    def mark_all_read(user_id: int | None = None) -> int:
        with get_db() as db:
            query = db.query(Notification).filter(Notification.is_read.is_(False))
            if user_id:
                query = query.filter((Notification.user_id == user_id) | (Notification.user_id.is_(None)))
            else:
                query = query.filter(Notification.user_id.is_(None))
            updated = query.update({"is_read": True}, synchronize_session=False)
            db.commit()
            return updated
