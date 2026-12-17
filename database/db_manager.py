import os
import sqlite3
from datetime import datetime
from config.settings import DB_PATH


class DatabaseManager:
    """Üretilen kliplerin ve analiz sonuçlarının SQLite veritabanı yönetimini sağlar."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS clips (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_video TEXT NOT NULL,
                    clip_path TEXT NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL NOT NULL,
                    hype_score REAL NOT NULL,
                    render_mode TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def add_clip_record(
        self,
        source_video: str,
        clip_path: str,
        start_time: float,
        end_time: float,
        hype_score: float,
        render_mode: str
    ) -> int:
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO clips (source_video, clip_path, start_time, end_time, hype_score, render_mode, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (source_video, clip_path, start_time, end_time, hype_score, render_mode, created_at))
            conn.commit()
            return cursor.lastrowid

    def get_recent_clips(self, limit: int = 25) -> list:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, source_video, clip_path, start_time, end_time, hype_score, render_mode, created_at
                FROM clips
                ORDER BY id DESC
                LIMIT ?
            """, (limit,))
            return cursor.fetchall()

    def delete_clip_record(self, clip_id: int) -> bool:
        """Belirtilen ID'ye sahip klibin veritabanı kaydını siler."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
            conn.commit()
            return cursor.rowcount > 0
