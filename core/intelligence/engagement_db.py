"""
Engagement Database — Tracks post performance to guide intelligence features.
"""
import sqlite3
import json
from pathlib import Path

class EngagementDB:
    def __init__(self, db_path: str = None):
        if db_path is None:
            # Default to data/intelligence/engagement.db
            base = Path(__file__).resolve().parent.parent.parent
            self.db_path = base / "data" / "intelligence" / "engagement.db"
        else:
            self.db_path = Path(db_path)
            
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            # posts table records verified/published posts and their initial state
            c.execute('''
                CREATE TABLE IF NOT EXISTS posts (
                    shortcode TEXT PRIMARY KEY,
                    template TEXT,
                    emotion_tag TEXT,
                    word_count INTEGER,
                    published_at TEXT
                )
            ''')
            # engagement table records metrics pulled later
            c.execute('''
                CREATE TABLE IF NOT EXISTS engagement (
                    shortcode TEXT PRIMARY KEY,
                    views INTEGER,
                    likes INTEGER,
                    comments INTEGER,
                    shares INTEGER,
                    score INTEGER,
                    last_updated TEXT,
                    FOREIGN KEY(shortcode) REFERENCES posts(shortcode)
                )
            ''')
            conn.commit()

    def record_post(self, shortcode: str, template: str, emotion_tag: str, word_count: int, published_at: str = None):
        """Record a post that was successfully generated/verified."""
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''
                INSERT OR REPLACE INTO posts (shortcode, template, emotion_tag, word_count, published_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (shortcode, template, emotion_tag, word_count, published_at))
            conn.commit()

    def update_engagement(self, shortcode: str, views: int, likes: int, comments: int, shares: int, score: int, updated_at: str):
        """Update metrics for a post."""
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''
                INSERT OR REPLACE INTO engagement (shortcode, views, likes, comments, shares, score, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (shortcode, views, likes, comments, shares, score, updated_at))
            conn.commit()

    def get_top_templates(self, limit=5) -> list[str]:
        """Returns the most successful templates by avg score."""
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''
                SELECT p.template, AVG(e.score) as avg_score, COUNT(p.shortcode) as num_posts
                FROM posts p
                JOIN engagement e ON p.shortcode = e.shortcode
                GROUP BY p.template
                HAVING num_posts >= 3
                ORDER BY avg_score DESC
                LIMIT ?
            ''', (limit,))
            results = c.fetchall()
            if results:
                return [row[0] for row in results]
            return []
            
    def get_best_template_for_emotion(self, emotion_tag: str) -> str:
        """Returns the best template for a specific emotion tag."""
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''
                SELECT p.template, AVG(e.score) as avg_score, COUNT(p.shortcode) as num_posts
                FROM posts p
                JOIN engagement e ON p.shortcode = e.shortcode
                WHERE p.emotion_tag = ?
                GROUP BY p.template
                HAVING num_posts >= 1
                ORDER BY avg_score DESC, num_posts DESC
                LIMIT 1
            ''', (emotion_tag,))
            result = c.fetchone()
            if result:
                return result[0]
            return None
