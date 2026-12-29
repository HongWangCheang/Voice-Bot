import sqlite3

from contextlib import closing, contextmanager
from pathlib import Path
from typing import NamedTuple

from app.conversation.memory_search import classify, relevance
from app.conversation.semantic_memory import needs_expansion, semantic_bonus


class Memory(NamedTuple):
    id: int
    content: str
    category: str


class LongTermMemory:

    # 设置长期记忆数据库路径
    def __init__(self, db_path=None):

        if db_path is None:
            db_path = Path(__file__).resolve().parents[2] / "data" / "memory.db"

        self.db_path = Path(db_path)


    # 打开数据库并确保记忆表存在
    @contextmanager
    def _connect(self):

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        with closing(sqlite3.connect(self.db_path)) as connection, connection:

            if connection.execute("PRAGMA user_version").fetchone()[0] < 2:
                self._migrate(connection)

            yield connection


    @staticmethod
    def _migrate(connection):
        # 在同一事务内完成旧表升级和分类，保留原来的 ID。
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL UNIQUE CHECK(length(trim(content)) > 0),
                category TEXT NOT NULL DEFAULT '其他'
            )
        """)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(memories)")}
        if "category" not in columns:
            connection.execute("ALTER TABLE memories ADD COLUMN category TEXT NOT NULL DEFAULT '其他'")
            connection.create_function("classify", 1, classify)
            connection.execute("UPDATE memories SET category = classify(content)")
        connection.execute("PRAGMA user_version = 2")


    # 保存一条长期记忆，跳过重复内容
    def add(self, content: str) -> bool:

        content = content.strip()

        if not content:
            return False

        with self._connect() as connection:

            result = connection.execute(
                "INSERT INTO memories (content, category) VALUES (?, ?) "
                "ON CONFLICT(content) DO NOTHING",
                (content, classify(content))
            )

            return result.rowcount == 1


    # 按 ID 获取全部长期记忆
    def get_all(self) -> list[tuple[int, str]]:
        return [(item.id, item.content) for item in self.entries()]


    def entries(self, limit=-1):
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, content, category FROM memories ORDER BY id LIMIT ?", (limit,)
            )
            return [Memory(*row) for row in rows]


    def get(self, memory_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, content, category FROM memories WHERE id = ?", (memory_id,)
            ).fetchone()
            return Memory(*row) if row else None


    def find_exact(self, content):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, content, category FROM memories WHERE content = ?", (content,)
            ).fetchone()
            return Memory(*row) if row else None


    def search(self, query, limit=4):
        return self._rank(relevance(query), limit)


    def recall(self, query, limit=4, *, expand=None):
        # 只在聊天时使用语义匹配，更新和删除仍走原来的 search。
        score = relevance(query, semantic=semantic_bonus(query))
        matches = self._rank(score, limit)
        if matches or expand is None or not needs_expansion(query) or not self.entries(limit=1):
            return matches

        # 等数据库连接关闭后再请求检索词，返回时按最新记录重新排序。
        hints = expand(query)
        if not hints:
            return matches
        score = relevance(query, semantic=semantic_bonus(query, hints))
        return self._rank(score, min(limit, 2))


    def _rank(self, score, limit):
        with self._connect() as connection:
            connection.create_function("relevance", 2, score)
            rows = connection.execute("""
                SELECT id, content, category, relevance(content, category) AS score
                FROM memories
                ORDER BY score DESC, id DESC
                LIMIT ?
            """, (limit,))
            return [Memory(*row[:3]) for row in rows if row[3] > 0]


    def update(self, item, content):
        # 确认期间若原记忆发生变化，避免覆盖新的内容。
        content = content.strip()
        if not content:
            raise ValueError("记忆内容不能为空。")

        with self._connect() as connection:
            result = connection.execute(
                "UPDATE memories SET content = ?, category = ? WHERE id = ? AND content = ?",
                (content, classify(content), item.id, item.content)
            )
            return result.rowcount == 1


    # 按 ID 删除指定的长期记忆
    def remove(self, memory_id: int, expected_content=None) -> bool:

        with self._connect() as connection:

            result = connection.execute(
                "DELETE FROM memories WHERE id = ? AND (? IS NULL OR content = ?)",
                (memory_id, expected_content, expected_content)
            )

            return result.rowcount == 1


    # 按内容删除指定的长期记忆
    def remove_content(self, content: str) -> bool:

        content = content.strip()

        if not content:
            return False

        with self._connect() as connection:

            result = connection.execute(
                "DELETE FROM memories WHERE content = ?",
                (content,)
            )

            return result.rowcount == 1
