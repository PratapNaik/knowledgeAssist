"""SQLite database management and models."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import json


class Database:
    """Manages SQLite database connection and schema."""

    def __init__(self, db_path: str = "data/briefing.db"):
        """Initialize database connection.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_schema()

    @contextmanager
    def get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize_schema(self):
        """Create all database tables if they don't exist."""
        schema = """
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('rss', 'site', 'api')),
            url TEXT NOT NULL UNIQUE,
            topic_tags TEXT,  -- JSON array
            priority REAL DEFAULT 0.5,
            enabled INTEGER DEFAULT 1,
            last_checked_at TEXT,
            parser_hints_json TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            canonical_url TEXT,
            title TEXT,
            author TEXT,
            published_at TEXT,
            fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
            language TEXT,
            raw_html_path TEXT,
            text TEXT,
            content_hash TEXT,
            FOREIGN KEY (source_id) REFERENCES sources(id),
            UNIQUE(canonical_url)
        );

        CREATE TABLE IF NOT EXISTS clusters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT,
            score REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS article_clusters (
            article_id INTEGER NOT NULL,
            cluster_id INTEGER NOT NULL,
            similarity REAL,
            PRIMARY KEY (article_id, cluster_id),
            FOREIGN KEY (article_id) REFERENCES articles(id),
            FOREIGN KEY (cluster_id) REFERENCES clusters(id)
        );

        CREATE TABLE IF NOT EXISTS summaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL,
            cluster_id INTEGER,
            style TEXT DEFAULT 'standard',
            word_count INTEGER,
            text TEXT,
            model TEXT,
            prompt_version TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (article_id) REFERENCES articles(id),
            FOREIGN KEY (cluster_id) REFERENCES clusters(id)
        );

        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            title TEXT,
            item_count INTEGER,
            status TEXT DEFAULT 'draft' CHECK(status IN ('draft', 'preview', 'published')),
            pdf_path TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            published_at TEXT
        );

        CREATE TABLE IF NOT EXISTS report_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id INTEGER NOT NULL,
            order_index INTEGER NOT NULL,
            title TEXT,
            source_name TEXT,
            url TEXT,
            summary_id INTEGER,
            words INTEGER,
            FOREIGN KEY (report_id) REFERENCES reports(id),
            FOREIGN KEY (summary_id) REFERENCES summaries(id)
        );

        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at TEXT DEFAULT CURRENT_TIMESTAMP,
            finished_at TEXT,
            status TEXT DEFAULT 'running' CHECK(status IN ('running', 'completed', 'failed')),
            metrics_json TEXT,
            errors_json TEXT
        );

        -- Indexes for common queries
        CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at DESC);
        CREATE INDEX IF NOT EXISTS idx_articles_source_id ON articles(source_id);
        CREATE INDEX IF NOT EXISTS idx_articles_content_hash ON articles(content_hash);
        CREATE INDEX IF NOT EXISTS idx_summaries_article_id ON summaries(article_id);
        CREATE INDEX IF NOT EXISTS idx_report_items_report_id ON report_items(report_id);
        """

        with self.get_connection() as conn:
            conn.executescript(schema)

    # Source management
    def add_source(
        self,
        name: str,
        source_type: str,
        url: str,
        topic_tags: Optional[list[str]] = None,
        priority: float = 0.5,
        parser_hints: Optional[dict] = None,
    ) -> int:
        """Add a new source to the database."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sources (name, type, url, topic_tags, priority, parser_hints_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    source_type,
                    url,
                    json.dumps(topic_tags or []),
                    priority,
                    json.dumps(parser_hints or {}),
                ),
            )
            return cursor.lastrowid

    def get_sources(self, enabled_only: bool = True) -> list[dict]:
        """Retrieve all sources."""
        with self.get_connection() as conn:
            query = "SELECT * FROM sources"
            if enabled_only:
                query += " WHERE enabled = 1"
            query += " ORDER BY priority DESC, name"

            cursor = conn.execute(query)
            sources = []
            for row in cursor.fetchall():
                source = dict(row)
                source['topic_tags'] = json.loads(source['topic_tags'])
                source['parser_hints'] = json.loads(source.get('parser_hints_json') or '{}')
                sources.append(source)
            return sources

    def update_source_last_checked(self, source_id: int):
        """Update last_checked_at timestamp for a source."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE sources SET last_checked_at = ? WHERE id = ?",
                (datetime.utcnow().isoformat(), source_id),
            )

    def disable_source(self, source_id: int):
        """Disable a source."""
        with self.get_connection() as conn:
            conn.execute("UPDATE sources SET enabled = 0 WHERE id = ?", (source_id,))

    # Article management
    def add_article(
        self,
        source_id: int,
        url: str,
        canonical_url: str,
        title: str,
        text: str,
        content_hash: str,
        author: Optional[str] = None,
        published_at: Optional[str] = None,
        language: Optional[str] = None,
        raw_html_path: Optional[str] = None,
    ) -> Optional[int]:
        """Add a new article to the database. Returns None if duplicate."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO articles
                    (source_id, url, canonical_url, title, author, published_at,
                     language, raw_html_path, text, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source_id,
                        url,
                        canonical_url,
                        title,
                        author,
                        published_at,
                        language,
                        raw_html_path,
                        text,
                        content_hash,
                    ),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            # Duplicate canonical_url
            return None

    def get_articles_since(
        self, since: Optional[str] = None, limit: Optional[int] = None
    ) -> list[dict]:
        """Get articles published since a given timestamp."""
        with self.get_connection() as conn:
            query = """
                SELECT a.*, s.name as source_name, s.priority as source_priority,
                       s.topic_tags
                FROM articles a
                JOIN sources s ON a.source_id = s.id
                WHERE s.enabled = 1
            """
            params = []

            if since:
                query += " AND a.published_at > ?"
                params.append(since)

            query += " ORDER BY a.published_at DESC"

            if limit:
                query += " LIMIT ?"
                params.append(limit)

            cursor = conn.execute(query, params)
            articles = []
            for row in cursor.fetchall():
                article = dict(row)
                article['topic_tags'] = json.loads(article.get('topic_tags') or '[]')
                articles.append(article)
            return articles

    def article_exists(self, canonical_url: str) -> bool:
        """Check if an article already exists by canonical URL."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT 1 FROM articles WHERE canonical_url = ?", (canonical_url,)
            )
            return cursor.fetchone() is not None

    # Summary management
    def add_summary(
        self,
        article_id: int,
        text: str,
        word_count: int,
        model: str,
        cluster_id: Optional[int] = None,
        style: str = "standard",
        prompt_version: str = "v1",
    ) -> int:
        """Add a summary for an article."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO summaries
                (article_id, cluster_id, style, word_count, text, model, prompt_version)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (article_id, cluster_id, style, word_count, text, model, prompt_version),
            )
            return cursor.lastrowid

    def get_summary_for_article(self, article_id: int) -> Optional[dict]:
        """Get the most recent summary for an article."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM summaries
                WHERE article_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (article_id,),
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    # Report management
    def create_report(self, date: str, title: str) -> int:
        """Create a new report."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO reports (date, title, item_count) VALUES (?, ?, 0)",
                (date, title),
            )
            return cursor.lastrowid

    def add_report_item(
        self,
        report_id: int,
        order_index: int,
        title: str,
        source_name: str,
        url: str,
        summary_id: int,
        words: int,
    ):
        """Add an item to a report."""
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO report_items
                (report_id, order_index, title, source_name, url, summary_id, words)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (report_id, order_index, title, source_name, url, summary_id, words),
            )
            # Update report item count
            conn.execute(
                "UPDATE reports SET item_count = item_count + 1 WHERE id = ?",
                (report_id,),
            )

    def update_report_status(
        self, report_id: int, status: str, pdf_path: Optional[str] = None
    ):
        """Update report status and optionally set PDF path."""
        with self.get_connection() as conn:
            if status == "published":
                conn.execute(
                    """
                    UPDATE reports
                    SET status = ?, pdf_path = ?, published_at = ?
                    WHERE id = ?
                    """,
                    (status, pdf_path, datetime.utcnow().isoformat(), report_id),
                )
            else:
                conn.execute(
                    "UPDATE reports SET status = ?, pdf_path = ? WHERE id = ?",
                    (status, pdf_path, report_id),
                )

    def get_report_by_date(self, date: str) -> Optional[dict]:
        """Get a report by date."""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM reports WHERE date = ?", (date,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_report_items(self, report_id: int) -> list[dict]:
        """Get all items for a report with their summaries."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT ri.*, s.text as summary_text, s.model
                FROM report_items ri
                JOIN summaries s ON ri.summary_id = s.id
                ORDER BY ri.order_index
                """,
                (report_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    # Run tracking
    def start_run(self) -> int:
        """Start a new pipeline run."""
        with self.get_connection() as conn:
            cursor = conn.execute("INSERT INTO runs (status) VALUES ('running')")
            return cursor.lastrowid

    def finish_run(
        self, run_id: int, status: str, metrics: Optional[dict] = None, errors: Optional[list] = None
    ):
        """Mark a run as completed or failed."""
        with self.get_connection() as conn:
            conn.execute(
                """
                UPDATE runs
                SET finished_at = ?, status = ?, metrics_json = ?, errors_json = ?
                WHERE id = ?
                """,
                (
                    datetime.utcnow().isoformat(),
                    status,
                    json.dumps(metrics or {}),
                    json.dumps(errors or []),
                    run_id,
                ),
            )

    def get_last_successful_run(self) -> Optional[dict]:
        """Get the timestamp of the last successful run."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM runs
                WHERE status = 'completed'
                ORDER BY finished_at DESC
                LIMIT 1
                """
            )
            row = cursor.fetchone()
            return dict(row) if row else None
