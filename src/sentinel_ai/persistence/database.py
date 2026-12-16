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
    (
        2,
        "coaching_workspace_tables",
        """
        CREATE TABLE IF NOT EXISTS training_plan_items (
            id TEXT PRIMARY KEY,
            report_id TEXT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            drill_description TEXT NOT NULL,
            target_frequency TEXT NOT NULL,
            completed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (report_id) REFERENCES match_reports(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_training_plan_created_at
            ON training_plan_items(created_at DESC);

        CREATE TABLE IF NOT EXISTS coaching_qa_entries (
            id TEXT PRIMARY KEY,
            report_id TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            source_mode TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (report_id) REFERENCES match_reports(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_coaching_qa_report_id
            ON coaching_qa_entries(report_id, created_at ASC);
        """,
    ),
    (
        3,
        "recording_timestamps",
        """
        ALTER TABLE recordings ADD COLUMN started_at TEXT;
        ALTER TABLE recordings ADD COLUMN ended_at TEXT;
        """,
    ),
    (
        4,
        "analysis_rich_findings",
        """
        ALTER TABLE match_reports ADD COLUMN map_confidence REAL NOT NULL DEFAULT 0.0;
        ALTER TABLE match_reports ADD COLUMN agent_confidence REAL NOT NULL DEFAULT 0.0;
        ALTER TABLE match_reports ADD COLUMN important_timestamps_json TEXT NOT NULL DEFAULT '[]';
        ALTER TABLE match_reports ADD COLUMN observable_events_json TEXT NOT NULL DEFAULT '[]';
        ALTER TABLE match_reports ADD COLUMN positive_decisions_json TEXT NOT NULL DEFAULT '[]';
        ALTER TABLE match_reports ADD COLUMN uncertain_observations_json TEXT NOT NULL DEFAULT '[]';
        ALTER TABLE match_reports ADD COLUMN areas_for_review_json TEXT NOT NULL DEFAULT '[]';
        ALTER TABLE mistake_evidences ADD COLUMN confidence REAL NOT NULL DEFAULT 0.8;
        ALTER TABLE mistake_evidences
            ADD COLUMN evidence_source TEXT NOT NULL DEFAULT 'screen_visual';
        """,
    ),
    (
        5,
        "coaching_knowledge_and_routines",
        """
        ALTER TABLE training_plan_items
            ADD COLUMN skill_being_trained TEXT NOT NULL DEFAULT 'Tactical Decision-Making';
        ALTER TABLE training_plan_items
            ADD COLUMN reason_for_training TEXT NOT NULL DEFAULT '';
        ALTER TABLE training_plan_items
            ADD COLUMN time_allocation TEXT NOT NULL DEFAULT '15 minutes';
        ALTER TABLE training_plan_items
            ADD COLUMN difficulty TEXT NOT NULL DEFAULT 'Intermediate';
        ALTER TABLE training_plan_items
            ADD COLUMN expected_learning_objective TEXT NOT NULL DEFAULT '';
        ALTER TABLE training_plan_items
            ADD COLUMN progress_evaluation TEXT NOT NULL DEFAULT '';

        CREATE TABLE IF NOT EXISTS knowledge_entries (
            id TEXT PRIMARY KEY,
            topic_key TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT NOT NULL,
            entry_type TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_knowledge_entries_topic
            ON knowledge_entries(topic_key, updated_at DESC);
        """,
    ),
    (
        6,
        "competitive_profile_and_riot",
        """
        CREATE TABLE IF NOT EXISTS competitive_profile (
            id TEXT PRIMARY KEY,
            riot_id TEXT,
            puuid TEXT,
            region TEXT NOT NULL,
            connection_state TEXT NOT NULL,
            account_verification_status TEXT NOT NULL,
            last_synced_at TEXT,
            current_rank TEXT NOT NULL,
            rank_division INTEGER,
            rr INTEGER,
            peak_rank TEXT,
            current_act TEXT NOT NULL,
            preferred_queue TEXT NOT NULL,
            primary_agents_json TEXT NOT NULL,
            secondary_agents_json TEXT NOT NULL,
            preferred_roles_json TEXT NOT NULL,
            experience_level TEXT NOT NULL,
            improvement_goals TEXT NOT NULL,
            rank_source TEXT NOT NULL,
            rank_verification_status TEXT NOT NULL,
            rank_updated_at TEXT NOT NULL,
            rr_provenance_json TEXT NOT NULL,
            profile_provenance_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS riot_match_records (
            match_id TEXT PRIMARY KEY,
            puuid TEXT NOT NULL,
            queue_id TEXT NOT NULL,
            is_ranked INTEGER NOT NULL,
            season_id TEXT NOT NULL,
            map_id TEXT NOT NULL,
            map_name TEXT NOT NULL,
            game_start_at TEXT NOT NULL,
            game_length_ms INTEGER NOT NULL,
            rounds_played INTEGER NOT NULL,
            team_won INTEGER,
            agent_id TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            kills INTEGER NOT NULL,
            deaths INTEGER NOT NULL,
            assists INTEGER NOT NULL,
            score INTEGER,
            headshots INTEGER,
            bodyshots INTEGER,
            legshots INTEGER,
            damage_dealt INTEGER,
            ability_casts_json TEXT NOT NULL,
            competitive_tier INTEGER,
            source TEXT NOT NULL,
            raw_coverage_note TEXT NOT NULL,
            round_stats_json TEXT NOT NULL,
            synced_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_riot_matches_puuid_queue_time
            ON riot_match_records(puuid, queue_id, game_start_at DESC);

        CREATE TABLE IF NOT EXISTS riot_sync_history (
            id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT NOT NULL,
            matches_added INTEGER NOT NULL DEFAULT 0,
            detail_message TEXT NOT NULL,
            error_code TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_riot_sync_time
            ON riot_sync_history(started_at DESC);

        CREATE TABLE IF NOT EXISTS rank_history (
            id TEXT PRIMARY KEY,
            rank_tier TEXT NOT NULL,
            rank_division INTEGER,
            rr INTEGER,
            season_label TEXT NOT NULL,
            source TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            note TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_rank_history_time
            ON rank_history(recorded_at DESC);

        CREATE TABLE IF NOT EXISTS riot_content_cache (
            cache_key TEXT PRIMARY KEY,
            version TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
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
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA temp_store = MEMORY;")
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
