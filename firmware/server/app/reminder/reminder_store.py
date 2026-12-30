"""提醒和长期记忆共用数据库，提醒表独立维护，不改动记忆表的版本号。"""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

from app.reminder.reminder_parser import Schedule, next_occurrence


LEASE_SECONDS = 300
RETRY_DELAYS = (15, 60)
STALE = "这条提醒已变更或正在播报，请重新查看提醒。"


@dataclass(frozen=True)
class Reminder:
    id: int
    content: str
    schedule: Schedule
    version: int = 0


def _reminder(row):
    number, content, trigger_at, repeat_type, version = row
    return Reminder(number, content, Schedule(trigger_at, repeat_type), version)


def _values(content, schedule):
    content = content.strip()
    if not content:
        raise ValueError("请告诉我要提醒你做什么。")
    if schedule.repeat_type not in ("once", "daily", "weekly"):
        raise ValueError("目前支持一次性、每天或每周提醒。")
    return content, schedule.trigger_at, schedule.repeat_type


class ReminderStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self._lock = Lock()
        self._ready = False

    @contextmanager
    def _connect(self):
        with self._lock:
            if not self._ready:
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.db_path)) as db, db:
                if not self._ready:
                    # trigger_at 保留原定时刻，ready_at 表示下次可领取时间或播放租约到期时间。
                    db.executescript("""
                        CREATE TABLE IF NOT EXISTS reminders (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            content TEXT NOT NULL,
                            trigger_at INTEGER NOT NULL,
                            repeat_type TEXT NOT NULL,
                            status TEXT NOT NULL DEFAULT 'pending',
                            ready_at INTEGER NOT NULL,
                            failures INTEGER NOT NULL DEFAULT 0,
                            version INTEGER NOT NULL DEFAULT 0,
                            created_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
                        );
                        CREATE INDEX IF NOT EXISTS reminders_due ON reminders(ready_at, id)
                            WHERE status IN ('pending', 'playing');
                        CREATE UNIQUE INDEX IF NOT EXISTS reminders_unique
                            ON reminders(content, trigger_at, repeat_type)
                            WHERE status IN ('pending', 'playing');
                    """)
                    self._ready = True
                try:
                    yield db
                except sqlite3.IntegrityError as error:
                    if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                        raise ValueError("已经有相同的提醒了。") from error
                    raise

    def create(self, content: str, schedule: Schedule) -> Reminder:
        values = _values(content, schedule)
        with self._connect() as db:
            result = db.execute("""
                INSERT INTO reminders(content, trigger_at, repeat_type, ready_at)
                VALUES (?, ?, ?, ?)
            """, (*values, schedule.trigger_at))
            return Reminder(result.lastrowid, values[0], schedule)

    def list_active(self) -> list[Reminder]:
        with self._connect() as db:
            rows = db.execute("""
                SELECT id, content, trigger_at, repeat_type, version FROM reminders
                WHERE status IN ('pending', 'playing') ORDER BY trigger_at, id
            """)
            return [_reminder(row) for row in rows]

    def update(self, item: Reminder, content: str, schedule: Schedule) -> Reminder:
        values = _values(content, schedule)
        with self._connect() as db:
            result = db.execute("""
                UPDATE reminders SET content=?, trigger_at=?, repeat_type=?, ready_at=?,
                    failures=0, version=version+1
                WHERE id=? AND version=? AND status='pending'
            """, (*values, schedule.trigger_at, item.id, item.version))
            if not result.rowcount:
                raise ValueError(STALE)
            return Reminder(item.id, values[0], schedule, item.version + 1)

    def cancel(self, item: Reminder) -> None:
        with self._connect() as db:
            result = db.execute("""
                UPDATE reminders SET status='cancelled', version=version+1
                WHERE id=? AND version=? AND status='pending'
            """, (item.id, item.version))
            if not result.rowcount:
                raise ValueError(STALE)

    def claim_due(self, now: int) -> Reminder | None:
        with self._connect() as db:
            # 空闲时只读。进程中断后，超时的播放任务也可以被重新领取。
            row = db.execute("""
                SELECT id, content, trigger_at, repeat_type, version FROM reminders
                WHERE status IN ('pending', 'playing') AND ready_at <= ?
                ORDER BY ready_at, id LIMIT 1
            """, (now,)).fetchone()
            if row is None:
                return None
            item = _reminder(row)
            result = db.execute("""
                UPDATE reminders SET status='playing', ready_at=?, version=version+1
                WHERE id=? AND version=? AND status IN ('pending', 'playing') AND ready_at <= ?
            """, (now + LEASE_SECONDS, item.id, item.version, now))
            return replace(item, version=item.version + 1) if result.rowcount else None

    def finish(self, item: Reminder, now: int, success: bool) -> None:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT failures FROM reminders WHERE id=? AND version=? AND status='playing'
            """, (item.id, item.version)).fetchone()
            if row is None:
                return

            failures = row[0]
            if not success and failures < len(RETRY_DELAYS):
                db.execute("""
                    UPDATE reminders SET status='pending', ready_at=?, failures=failures+1,
                        version=version+1 WHERE id=?
                """, (now + RETRY_DELAYS[failures], item.id))
                return

            # 成功或用完当前周期的重试次数后，从原定本地时间推算下一次。
            following = next_occurrence(item.schedule, max(now, item.schedule.trigger_at))
            if following is not None:
                result = db.execute("""
                    UPDATE OR IGNORE reminders SET status='pending', trigger_at=?, ready_at=?,
                        failures=0, version=version+1 WHERE id=?
                """, (following.trigger_at, following.trigger_at, item.id))
                if result.rowcount:
                    return
                # 若下个周期已有相同提醒，由该条记录负责后续播报。

            db.execute("""
                UPDATE reminders SET status=?, version=version+1 WHERE id=?
            """, ("completed" if success else "failed", item.id))
