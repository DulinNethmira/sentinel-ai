"""SQLite database connection manager and versioned schema migrations."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger("sentinel_ai.persistence.database")

_MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        "initial_schema",
        """
        CREATE TABLE IF NOT EXISTS recordings (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            file_path TEXT NOT NULL,
            source_name TEXT NOT NULL,
            quality_preset TEXT NOT NULL,
            duration_seconds REAL NOT NULL DEFAULT 0.0,
            width INTEGER NOT NULL DEFAULT 0,
            height INTEGER NOT NULL DEFAULT 0,
            fps INTEGER NOT NULL DEFAULT 30,
            file_size_bytes INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_recordings_created_at
            ON recordings(created_at DESC);

        CREATE TABLE IF NOT EXISTS match_reports (
            id TEXT PRIMARY KEY,
            recording_id TEXT NOT NULL,
            model_used TEXT NOT NULL,
            map_name TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            agent_role TEXT NOT NULL,
            match_outcome TEXT NOT NULL,
            scoreline TEXT NOT NULL,
            overall_rating REAL NOT NULL,
            executive_summary TEXT NOT NULL,
            mechanical_summary TEXT NOT NULL,
            tactical_summary TEXT NOT NULL,
            economy_summary TEXT NOT NULL,
            skill_scores_json TEXT NOT NULL,
            round_summaries_json TEXT NOT NULL,
            recommendations_json TEXT NOT NULL,
            spoken_script TEXT NOT NULL DEFAULT '',
            token_usage_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (recording_id) REFERENCES recordings(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_match_reports_recording_id
            ON match_reports(recording_id);
        CREATE INDEX IF NOT EXISTS idx_match_reports_created_at
            ON match_reports(created_at DESC);

        CREATE TABLE IF NOT EXISTS mistake_evidences (
            id TEXT PRIMARY KEY,
            report_id TEXT NOT NULL,
            round_number INTEGER,
            timestamp_seconds REAL NOT NULL,
            category TEXT NOT NULL,
            mistake_code TEXT NOT NULL,
            title TEXT NOT NULL,
            severity TEXT NOT NULL,
            visual_evidence TEXT NOT NULL,
            impact_explanation TEXT NOT NULL,
            corrective_action TEXT NOT NULL,
            thumbnail_path TEXT,
            FOREIGN KEY (report_id) REFERENCES match_reports(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_mistakes_report_id
            ON mistake_evidences(report_id);
        CREATE INDEX IF NOT EXISTS idx_mistakes_code
            ON mistake_evidences(mistake_code);

        CREATE TABLE IF NOT EXISTS coaching_audio_assets (
            id TEXT PRIMARY KEY,
            report_id TEXT NOT NULL,
            voice_name TEXT NOT NULL,
            model_used TEXT NOT NULL,
            file_path TEXT NOT NULL,
            duration_seconds REAL NOT NULL DEFAULT 0.0,
            script_text TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (report_id) REFERENCES match_reports(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_audio_report_id
            ON coaching_audio_assets(report_id);

        CREATE TABLE IF NOT EXISTS player_profile (
            id TEXT PRIMARY KEY,
            player_tag TEXT NOT NULL,
            primary_roles_json TEXT NOT NULL,
            favorite_agents_json TEXT NOT NULL,
            current_skill_scores_json TEXT NOT NULL,
            recurring_weaknesses_json TEXT NOT NULL,
            total_matches_analyzed INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS player_skill_snapshots (
            id TEXT PRIMARY KEY,
            report_id TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            scores_json TEXT NOT NULL,
            FOREIGN KEY (report_id) REFERENCES match_reports(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_skill_snapshots_recorded_at
            ON player_skill_snapshots(recorded_at ASC);
        """,
    ),
]


class DatabaseManager:
    """Manages SQLite connections, WAL mode, foreign keys, and migrations."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self._db_path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection with transactional commit/rollback."""
        conn = sqlite3.connect(self._db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> int:
        """Apply any pending schema migrations and return the latest schema version."""
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                """
            )
            applied_rows = conn.execute("SELECT version FROM schema_migrations;").fetchall()
            applied_versions = {int(row["version"]) for row in applied_rows}

            latest_version = max(applied_versions, default=0)
            for version, name, ddl in _MIGRATIONS:
                if version in applied_versions:
                    continue
                logger.info("Applying database migration %03d (%s)", version, name)
                conn.executescript(ddl)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (?, ?);",
                    (version, name),
                )
                latest_version = max(latest_version, version)

        return latest_version
