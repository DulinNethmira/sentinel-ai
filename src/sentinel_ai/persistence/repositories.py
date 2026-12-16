"""Typed SQLite repositories for recordings, reports, audio assets, and player profile."""

from __future__ import annotations

import json
from datetime import datetime

from pydantic import TypeAdapter

from sentinel_ai.persistence.database import DatabaseManager
from sentinel_ai.persistence.models import (
    AgentRole,
    CoachingAudioAsset,
    CoachingQAEntry,
    CoachingRecommendation,
    ContentCacheEntry,
    DataProvenance,
    ImportantTimestamp,
    KnowledgeEntry,
    MatchAnalysisReport,
    MistakeEvidence,
    ObservableEvent,
    PlayerCompetitiveProfile,
    PlayerProfile,
    PlayerSkillSnapshot,
    RankHistoryEntry,
    RecordingSession,
    RecordingStatus,
    RecurringWeakness,
    ReviewArea,
    RiotMatchRecord,
    RiotSyncLogEntry,
    RoundSummary,
    SkillScores,
    StructuredFinding,
    TokenUsageSummary,
    TrainingPlanItem,
    utc_now,
)

_ROUND_LIST_ADAPTER = TypeAdapter(list[RoundSummary])
_REC_LIST_ADAPTER = TypeAdapter(list[CoachingRecommendation])
_WEAKNESS_LIST_ADAPTER = TypeAdapter(list[RecurringWeakness])
_ROLE_LIST_ADAPTER = TypeAdapter(list[AgentRole])
_TS_LIST_ADAPTER = TypeAdapter(list[ImportantTimestamp])
_EVENT_LIST_ADAPTER = TypeAdapter(list[ObservableEvent])
_FINDING_LIST_ADAPTER = TypeAdapter(list[StructuredFinding])
_REVIEW_LIST_ADAPTER = TypeAdapter(list[ReviewArea])


class RecordingRepository:
    """Persistence operations for local gameplay recordings."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def create(self, session: RecordingSession) -> RecordingSession:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO recordings (
                    id, title, file_path, source_name, quality_preset,
                    duration_seconds, width, height, fps, file_size_bytes,
                    status, notes, started_at, ended_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    session.id,
                    session.title,
                    session.file_path,
                    session.source_name,
                    session.quality_preset,
                    session.duration_seconds,
                    session.width,
                    session.height,
                    session.fps,
                    session.file_size_bytes,
                    session.status,
                    session.notes,
                    session.started_at.isoformat() if session.started_at else None,
                    session.ended_at.isoformat() if session.ended_at else None,
                    session.created_at.isoformat(),
                    session.updated_at.isoformat(),
                ),
            )
        return session

    def get(self, recording_id: str) -> RecordingSession | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM recordings WHERE id = ?;",
                (recording_id,),
            ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def list_all(self, limit: int = 100) -> list[RecordingSession]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM recordings ORDER BY created_at DESC LIMIT ?;",
                (limit,),
            ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def update_status(self, recording_id: str, status: RecordingStatus) -> None:
        with self._db.connect() as conn:
            conn.execute(
                "UPDATE recordings SET status = ?, updated_at = ? WHERE id = ?;",
                (status, utc_now().isoformat(), recording_id),
            )

    def update_metadata(
        self,
        recording_id: str,
        *,
        duration_seconds: float,
        width: int,
        height: int,
        fps: int,
        file_size_bytes: int,
        status: RecordingStatus | None = None,
        ended_at: datetime | None = None,
        notes: str | None = None,
    ) -> None:
        clauses = [
            "duration_seconds = ?",
            "width = ?",
            "height = ?",
            "fps = ?",
            "file_size_bytes = ?",
            "updated_at = ?",
        ]
        params: list[object] = [
            duration_seconds,
            width,
            height,
            fps,
            file_size_bytes,
            utc_now().isoformat(),
        ]
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if ended_at is not None:
            clauses.append("ended_at = ?")
            params.append(ended_at.isoformat())
        if notes is not None:
            clauses.append("notes = ?")
            params.append(notes)
        params.append(recording_id)

        with self._db.connect() as conn:
            conn.execute(
                f"UPDATE recordings SET {', '.join(clauses)} WHERE id = ?;",
                params,
            )

    def delete(self, recording_id: str) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM recordings WHERE id = ?;", (recording_id,))
        return cur.rowcount > 0

    def delete_all(self) -> int:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM recordings;")
        return int(cur.rowcount)

    @staticmethod
    def _row_to_model(row: object) -> RecordingSession:
        keys = set(row.keys()) if hasattr(row, "keys") else set()
        started_raw = row["started_at"] if "started_at" in keys else None
        ended_raw = row["ended_at"] if "ended_at" in keys else None
        return RecordingSession(
            id=row["id"],
            title=row["title"],
            file_path=row["file_path"],
            source_name=row["source_name"],
            quality_preset=row["quality_preset"],
            duration_seconds=row["duration_seconds"],
            width=row["width"],
            height=row["height"],
            fps=row["fps"],
            file_size_bytes=row["file_size_bytes"],
            status=row["status"],
            notes=row["notes"],
            started_at=datetime.fromisoformat(started_raw) if started_raw else None,
            ended_at=datetime.fromisoformat(ended_raw) if ended_raw else None,
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )


class AnalysisRepository:
    """Persistence operations for match analysis reports and mistake evidences."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def save_report(self, report: MatchAnalysisReport) -> MatchAnalysisReport:
        normalized_mistakes = [
            mistake.model_copy(update={"report_id": report.id}) for mistake in report.mistakes
        ]
        stored_report = report.model_copy(update={"mistakes": normalized_mistakes})

        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO match_reports (
                    id, recording_id, model_used, map_name, map_confidence,
                    agent_name, agent_role, agent_confidence,
                    match_outcome, scoreline, overall_rating,
                    executive_summary, mechanical_summary, tactical_summary, economy_summary,
                    skill_scores_json, round_summaries_json,
                    important_timestamps_json, observable_events_json,
                    positive_decisions_json, uncertain_observations_json,
                    areas_for_review_json, recommendations_json,
                    spoken_script, token_usage_json, created_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                );
                """,
                (
                    stored_report.id,
                    stored_report.recording_id,
                    stored_report.model_used,
                    stored_report.map_name,
                    stored_report.map_confidence,
                    stored_report.agent_name,
                    stored_report.agent_role,
                    stored_report.agent_confidence,
                    stored_report.match_outcome,
                    stored_report.scoreline,
                    stored_report.overall_rating,
                    stored_report.executive_summary,
                    stored_report.mechanical_summary,
                    stored_report.tactical_summary,
                    stored_report.economy_summary,
                    stored_report.skill_scores.model_dump_json(),
                    _ROUND_LIST_ADAPTER.dump_json(stored_report.round_summaries).decode("utf-8"),
                    _TS_LIST_ADAPTER.dump_json(stored_report.important_timestamps).decode("utf-8"),
                    _EVENT_LIST_ADAPTER.dump_json(stored_report.observable_events).decode("utf-8"),
                    _FINDING_LIST_ADAPTER.dump_json(stored_report.positive_decisions).decode(
                        "utf-8"
                    ),
                    _FINDING_LIST_ADAPTER.dump_json(stored_report.uncertain_observations).decode(
                        "utf-8"
                    ),
                    _REVIEW_LIST_ADAPTER.dump_json(stored_report.areas_for_review).decode("utf-8"),
                    _REC_LIST_ADAPTER.dump_json(stored_report.recommendations).decode("utf-8"),
                    stored_report.spoken_script,
                    stored_report.token_usage.model_dump_json(),
                    stored_report.created_at.isoformat(),
                ),
            )

            for mistake in normalized_mistakes:
                conn.execute(
                    """
                    INSERT INTO mistake_evidences (
                        id, report_id, round_number, timestamp_seconds,
                        category, mistake_code, title, severity,
                        visual_evidence, impact_explanation, corrective_action,
                        confidence, evidence_source, thumbnail_path
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        mistake.id,
                        stored_report.id,
                        mistake.round_number,
                        mistake.timestamp_seconds,
                        mistake.category,
                        mistake.mistake_code,
                        mistake.title,
                        mistake.severity,
                        mistake.visual_evidence,
                        mistake.impact_explanation,
                        mistake.corrective_action,
                        mistake.confidence,
                        mistake.evidence_source,
                        mistake.thumbnail_path,
                    ),
                )

        return stored_report

    def get_report(self, report_id: str) -> MatchAnalysisReport | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM match_reports WHERE id = ?;",
                (report_id,),
            ).fetchone()
            if row is None:
                return None
            mistake_rows = self._fetch_mistake_rows(conn, report_id)
        return self._row_to_report(row, mistake_rows)

    def get_latest_for_recording(self, recording_id: str) -> MatchAnalysisReport | None:
        with self._db.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM match_reports
                WHERE recording_id = ?
                ORDER BY created_at DESC
                LIMIT 1;
                """,
                (recording_id,),
            ).fetchone()
            if row is None:
                return None
            mistake_rows = self._fetch_mistake_rows(conn, row["id"])
        return self._row_to_report(row, mistake_rows)

    def list_reports(self, limit: int = 100) -> list[MatchAnalysisReport]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM match_reports ORDER BY created_at DESC LIMIT ?;",
                (limit,),
            ).fetchall()
            reports: list[MatchAnalysisReport] = []
            for row in rows:
                mistake_rows = self._fetch_mistake_rows(conn, row["id"])
                reports.append(self._row_to_report(row, mistake_rows))
        return reports

    def delete_all_reports(self) -> int:
        """Delete all match reports (cascading reports/mistakes/audio/snapshots/QA)."""
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM match_reports;")
            conn.execute(
                "UPDATE recordings SET status = 'recorded' "
                "WHERE status IN ('analyzed', 'analyzing');"
            )
        return int(cur.rowcount)

    @staticmethod
    def _fetch_mistake_rows(conn: object, report_id: str) -> list[object]:
        return conn.execute(
            """
            SELECT * FROM mistake_evidences
            WHERE report_id = ?
            ORDER BY timestamp_seconds ASC;
            """,
            (report_id,),
        ).fetchall()

    @staticmethod
    def _row_to_report(row: object, mistake_rows: list[object]) -> MatchAnalysisReport:
        row_keys = set(row.keys()) if hasattr(row, "keys") else set()
        mistakes = []
        for m in mistake_rows:
            m_keys = set(m.keys()) if hasattr(m, "keys") else set()
            mistakes.append(
                MistakeEvidence(
                    id=m["id"],
                    report_id=m["report_id"],
                    round_number=m["round_number"],
                    timestamp_seconds=m["timestamp_seconds"],
                    category=m["category"],
                    mistake_code=m["mistake_code"],
                    title=m["title"],
                    severity=m["severity"],
                    visual_evidence=m["visual_evidence"],
                    impact_explanation=m["impact_explanation"],
                    corrective_action=m["corrective_action"],
                    confidence=float(m["confidence"]) if "confidence" in m_keys else 0.8,
                    evidence_source=(
                        m["evidence_source"] if "evidence_source" in m_keys else "screen_visual"
                    ),
                    thumbnail_path=m["thumbnail_path"],
                )
            )
        return MatchAnalysisReport(
            id=row["id"],
            recording_id=row["recording_id"],
            model_used=row["model_used"],
            map_name=row["map_name"],
            map_confidence=float(row["map_confidence"]) if "map_confidence" in row_keys else 0.0,
            agent_name=row["agent_name"],
            agent_role=row["agent_role"],
            agent_confidence=(
                float(row["agent_confidence"]) if "agent_confidence" in row_keys else 0.0
            ),
            match_outcome=row["match_outcome"],
            scoreline=row["scoreline"],
            overall_rating=row["overall_rating"],
            executive_summary=row["executive_summary"],
            mechanical_summary=row["mechanical_summary"],
            tactical_summary=row["tactical_summary"],
            economy_summary=row["economy_summary"],
            skill_scores=SkillScores.model_validate_json(row["skill_scores_json"]),
            round_summaries=_ROUND_LIST_ADAPTER.validate_json(row["round_summaries_json"]),
            important_timestamps=(
                _TS_LIST_ADAPTER.validate_json(row["important_timestamps_json"])
                if "important_timestamps_json" in row_keys
                else []
            ),
            observable_events=(
                _EVENT_LIST_ADAPTER.validate_json(row["observable_events_json"])
                if "observable_events_json" in row_keys
                else []
            ),
            positive_decisions=(
                _FINDING_LIST_ADAPTER.validate_json(row["positive_decisions_json"])
                if "positive_decisions_json" in row_keys
                else []
            ),
            mistakes=mistakes,
            uncertain_observations=(
                _FINDING_LIST_ADAPTER.validate_json(row["uncertain_observations_json"])
                if "uncertain_observations_json" in row_keys
                else []
            ),
            areas_for_review=(
                _REVIEW_LIST_ADAPTER.validate_json(row["areas_for_review_json"])
                if "areas_for_review_json" in row_keys
                else []
            ),
            recommendations=_REC_LIST_ADAPTER.validate_json(row["recommendations_json"]),
            spoken_script=row["spoken_script"],
            token_usage=TokenUsageSummary.model_validate_json(row["token_usage_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )


class AudioRepository:
    """Persistence operations for synthesized coaching audio assets."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def save(self, asset: CoachingAudioAsset) -> CoachingAudioAsset:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO coaching_audio_assets (
                    id, report_id, voice_name, model_used, file_path,
                    duration_seconds, script_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    asset.id,
                    asset.report_id,
                    asset.voice_name,
                    asset.model_used,
                    asset.file_path,
                    asset.duration_seconds,
                    asset.script_text,
                    asset.created_at.isoformat(),
                ),
            )
        return asset

    def list_for_report(self, report_id: str) -> list[CoachingAudioAsset]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM coaching_audio_assets
                WHERE report_id = ?
                ORDER BY created_at DESC;
                """,
                (report_id,),
            ).fetchall()
        return [
            CoachingAudioAsset(
                id=row["id"],
                report_id=row["report_id"],
                voice_name=row["voice_name"],
                model_used=row["model_used"],
                file_path=row["file_path"],
                duration_seconds=row["duration_seconds"],
                script_text=row["script_text"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def list_all(self, limit: int = 200) -> list[CoachingAudioAsset]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM coaching_audio_assets
                ORDER BY created_at DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
        return [
            CoachingAudioAsset(
                id=row["id"],
                report_id=row["report_id"],
                voice_name=row["voice_name"],
                model_used=row["model_used"],
                file_path=row["file_path"],
                duration_seconds=row["duration_seconds"],
                script_text=row["script_text"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def find_cached(
        self,
        *,
        report_id: str,
        voice_name: str,
        model_used: str,
        script_text: str,
    ) -> CoachingAudioAsset | None:
        with self._db.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM coaching_audio_assets
                WHERE report_id = ? AND voice_name = ? AND model_used = ? AND script_text = ?
                ORDER BY created_at DESC
                LIMIT 1;
                """,
                (report_id, voice_name, model_used, script_text),
            ).fetchone()
        if row is None:
            return None
        return CoachingAudioAsset(
            id=row["id"],
            report_id=row["report_id"],
            voice_name=row["voice_name"],
            model_used=row["model_used"],
            file_path=row["file_path"],
            duration_seconds=row["duration_seconds"],
            script_text=row["script_text"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def delete(self, asset_id: str) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute(
                "DELETE FROM coaching_audio_assets WHERE id = ?;",
                (asset_id,),
            )
        return cur.rowcount > 0


class ProfileRepository:
    """Persistence operations for the player profile and historical skill snapshots."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get_or_create_profile(self, profile_id: str = "default_player") -> PlayerProfile:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM player_profile WHERE id = ?;",
                (profile_id,),
            ).fetchone()
            if row is not None:
                return self._row_to_profile(row)

            profile = PlayerProfile(id=profile_id)
            self._upsert_in_conn(conn, profile)
            return profile

    def save_profile(self, profile: PlayerProfile) -> PlayerProfile:
        updated = profile.model_copy(update={"updated_at": utc_now()})
        with self._db.connect() as conn:
            self._upsert_in_conn(conn, updated)
        return updated

    def reset_profile(self, profile_id: str = "default_player") -> PlayerProfile:
        """Clear accumulated match history & weaknesses while keeping player tag."""
        current = self.get_or_create_profile(profile_id)
        reset = PlayerProfile(
            id=profile_id,
            player_tag=current.player_tag,
            primary_roles=list(current.primary_roles),
            favorite_agents=list(current.favorite_agents),
        )
        return self.save_profile(reset)

    def add_skill_snapshot(self, snapshot: PlayerSkillSnapshot) -> PlayerSkillSnapshot:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO player_skill_snapshots (id, report_id, recorded_at, scores_json)
                VALUES (?, ?, ?, ?);
                """,
                (
                    snapshot.id,
                    snapshot.report_id,
                    snapshot.recorded_at.isoformat(),
                    snapshot.scores.model_dump_json(),
                ),
            )
        return snapshot

    def list_skill_snapshots(self, limit: int = 100) -> list[PlayerSkillSnapshot]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM player_skill_snapshots
                ORDER BY recorded_at ASC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
        return [
            PlayerSkillSnapshot(
                id=row["id"],
                report_id=row["report_id"],
                recorded_at=datetime.fromisoformat(row["recorded_at"]),
                scores=SkillScores.model_validate_json(row["scores_json"]),
            )
            for row in rows
        ]

    @staticmethod
    def _upsert_in_conn(conn: object, profile: PlayerProfile) -> None:
        conn.execute(
            """
            INSERT INTO player_profile (
                id, player_tag, primary_roles_json, favorite_agents_json,
                current_skill_scores_json, recurring_weaknesses_json,
                total_matches_analyzed, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                player_tag = excluded.player_tag,
                primary_roles_json = excluded.primary_roles_json,
                favorite_agents_json = excluded.favorite_agents_json,
                current_skill_scores_json = excluded.current_skill_scores_json,
                recurring_weaknesses_json = excluded.recurring_weaknesses_json,
                total_matches_analyzed = excluded.total_matches_analyzed,
                updated_at = excluded.updated_at;
            """,
            (
                profile.id,
                profile.player_tag,
                _ROLE_LIST_ADAPTER.dump_json(profile.primary_roles).decode("utf-8"),
                json.dumps(profile.favorite_agents),
                profile.current_skill_scores.model_dump_json(),
                _WEAKNESS_LIST_ADAPTER.dump_json(profile.recurring_weaknesses).decode("utf-8"),
                profile.total_matches_analyzed,
                profile.updated_at.isoformat(),
            ),
        )

    @staticmethod
    def _row_to_profile(row: object) -> PlayerProfile:
        return PlayerProfile(
            id=row["id"],
            player_tag=row["player_tag"],
            primary_roles=_ROLE_LIST_ADAPTER.validate_json(row["primary_roles_json"]),
            favorite_agents=json.loads(row["favorite_agents_json"]),
            current_skill_scores=SkillScores.model_validate_json(row["current_skill_scores_json"]),
            recurring_weaknesses=_WEAKNESS_LIST_ADAPTER.validate_json(
                row["recurring_weaknesses_json"]
            ),
            total_matches_analyzed=row["total_matches_analyzed"],
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )


class CoachingWorkspaceRepository:
    """Persistence operations for Coaching Centre training plans and Q&A history."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def add_training_item(self, item: TrainingPlanItem) -> TrainingPlanItem:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO training_plan_items (
                    id, report_id, title, category, skill_being_trained,
                    reason_for_training, drill_description, time_allocation,
                    difficulty, expected_learning_objective, progress_evaluation,
                    target_frequency, completed, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    item.id,
                    item.report_id,
                    item.title,
                    item.category,
                    item.skill_being_trained,
                    item.reason_for_training,
                    item.drill_description,
                    item.time_allocation,
                    item.difficulty,
                    item.expected_learning_objective,
                    item.progress_evaluation,
                    item.target_frequency,
                    1 if item.completed else 0,
                    item.created_at.isoformat(),
                    item.updated_at.isoformat(),
                ),
            )
        return item

    def list_training_items(self) -> list[TrainingPlanItem]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM training_plan_items
                ORDER BY completed ASC, created_at DESC;
                """
            ).fetchall()
        items: list[TrainingPlanItem] = []
        for row in rows:
            keys = set(row.keys()) if hasattr(row, "keys") else set()
            items.append(
                TrainingPlanItem(
                    id=row["id"],
                    report_id=row["report_id"],
                    title=row["title"],
                    category=row["category"],
                    skill_being_trained=(
                        row["skill_being_trained"]
                        if "skill_being_trained" in keys
                        else "Tactical Decision-Making"
                    ),
                    reason_for_training=(
                        row["reason_for_training"] if "reason_for_training" in keys else ""
                    ),
                    drill_description=row["drill_description"],
                    time_allocation=(
                        row["time_allocation"] if "time_allocation" in keys else "15 minutes"
                    ),
                    difficulty=row["difficulty"] if "difficulty" in keys else "Intermediate",
                    expected_learning_objective=(
                        row["expected_learning_objective"]
                        if "expected_learning_objective" in keys
                        else ""
                    ),
                    progress_evaluation=(
                        row["progress_evaluation"] if "progress_evaluation" in keys else ""
                    ),
                    target_frequency=row["target_frequency"],
                    completed=bool(row["completed"]),
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                )
            )
        return items

    def set_training_item_completed(self, item_id: str, completed: bool) -> None:
        with self._db.connect() as conn:
            conn.execute(
                """
                UPDATE training_plan_items
                SET completed = ?, updated_at = ?
                WHERE id = ?;
                """,
                (1 if completed else 0, utc_now().isoformat(), item_id),
            )

    def delete_training_item(self, item_id: str) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM training_plan_items WHERE id = ?;", (item_id,))
        return cur.rowcount > 0

    def clear_training_items(self) -> int:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM training_plan_items;")
        return int(cur.rowcount)

    def add_qa_entry(self, entry: CoachingQAEntry) -> CoachingQAEntry:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO coaching_qa_entries (
                    id, report_id, question, answer, source_mode, created_at
                ) VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    entry.id,
                    entry.report_id,
                    entry.question,
                    entry.answer,
                    entry.source_mode,
                    entry.created_at.isoformat(),
                ),
            )
        return entry

    def list_qa_for_report(self, report_id: str) -> list[CoachingQAEntry]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM coaching_qa_entries
                WHERE report_id = ?
                ORDER BY created_at ASC;
                """,
                (report_id,),
            ).fetchall()
        return [
            CoachingQAEntry(
                id=row["id"],
                report_id=row["report_id"],
                question=row["question"],
                answer=row["answer"],
                source_mode=row["source_mode"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]


class KnowledgeRepository:
    """Persistence operations for user coaching notes and imported reference material."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def add_entry(self, entry: KnowledgeEntry) -> KnowledgeEntry:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_entries (
                    id, topic_key, title, content, source, entry_type, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    entry.id,
                    entry.topic_key,
                    entry.title,
                    entry.content,
                    entry.source,
                    entry.entry_type,
                    entry.created_at.isoformat(),
                    entry.updated_at.isoformat(),
                ),
            )
        return entry

    def list_entries(self, topic_key: str | None = None) -> list[KnowledgeEntry]:
        with self._db.connect() as conn:
            if topic_key:
                rows = conn.execute(
                    """
                    SELECT * FROM knowledge_entries
                    WHERE topic_key = ?
                    ORDER BY updated_at DESC;
                    """,
                    (topic_key,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM knowledge_entries ORDER BY updated_at DESC;"
                ).fetchall()
        return [
            KnowledgeEntry(
                id=row["id"],
                topic_key=row["topic_key"],
                title=row["title"],
                content=row["content"],
                source=row["source"],
                entry_type=row["entry_type"],
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]

    def delete_entry(self, entry_id: str) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM knowledge_entries WHERE id = ?;", (entry_id,))
        return cur.rowcount > 0


class CompetitiveProfileRepository:
    """Persistence for competitive profile, rank history, and Riot connection metadata."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get_or_create(self, profile_id: str = "default_player") -> PlayerCompetitiveProfile:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM competitive_profile WHERE id = ?;",
                (profile_id,),
            ).fetchone()
            if row is not None:
                return self._row_to_profile(row)
            profile = PlayerCompetitiveProfile(id=profile_id)
            self._upsert_in_conn(conn, profile)
            return profile

    def save(self, profile: PlayerCompetitiveProfile) -> PlayerCompetitiveProfile:
        updated = profile.model_copy(update={"updated_at": utc_now()})
        with self._db.connect() as conn:
            self._upsert_in_conn(conn, updated)
        return updated

    def add_rank_history(self, entry: RankHistoryEntry) -> RankHistoryEntry:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO rank_history (
                    id, rank_tier, rank_division, rr, season_label,
                    source, verification_status, recorded_at, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    entry.id,
                    entry.rank_tier,
                    entry.rank_division,
                    entry.rr,
                    entry.season_label,
                    entry.source,
                    entry.verification_status,
                    entry.recorded_at.isoformat(),
                    entry.note,
                ),
            )
        return entry

    def list_rank_history(self, limit: int = 50) -> list[RankHistoryEntry]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM rank_history ORDER BY recorded_at DESC LIMIT ?;",
                (limit,),
            ).fetchall()
        return [
            RankHistoryEntry(
                id=row["id"],
                rank_tier=row["rank_tier"],
                rank_division=row["rank_division"],
                rr=row["rr"],
                season_label=row["season_label"],
                source=row["source"],
                verification_status=row["verification_status"],
                recorded_at=datetime.fromisoformat(row["recorded_at"]),
                note=row["note"],
            )
            for row in rows
        ]

    @staticmethod
    def _upsert_in_conn(conn: object, profile: PlayerCompetitiveProfile) -> None:
        conn.execute(
            """
            INSERT INTO competitive_profile (
                id, riot_id, puuid, region, connection_state,
                account_verification_status, last_synced_at,
                current_rank, rank_division, rr, peak_rank, current_act,
                preferred_queue, primary_agents_json, secondary_agents_json,
                preferred_roles_json, experience_level, improvement_goals,
                rank_source, rank_verification_status, rank_updated_at,
                rr_provenance_json, profile_provenance_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                riot_id = excluded.riot_id,
                puuid = excluded.puuid,
                region = excluded.region,
                connection_state = excluded.connection_state,
                account_verification_status = excluded.account_verification_status,
                last_synced_at = excluded.last_synced_at,
                current_rank = excluded.current_rank,
                rank_division = excluded.rank_division,
                rr = excluded.rr,
                peak_rank = excluded.peak_rank,
                current_act = excluded.current_act,
                preferred_queue = excluded.preferred_queue,
                primary_agents_json = excluded.primary_agents_json,
                secondary_agents_json = excluded.secondary_agents_json,
                preferred_roles_json = excluded.preferred_roles_json,
                experience_level = excluded.experience_level,
                improvement_goals = excluded.improvement_goals,
                rank_source = excluded.rank_source,
                rank_verification_status = excluded.rank_verification_status,
                rank_updated_at = excluded.rank_updated_at,
                rr_provenance_json = excluded.rr_provenance_json,
                profile_provenance_json = excluded.profile_provenance_json,
                updated_at = excluded.updated_at;
            """,
            (
                profile.id,
                profile.riot_id,
                profile.puuid,
                profile.region,
                profile.connection_state,
                profile.account_verification_status,
                profile.last_synced_at.isoformat() if profile.last_synced_at else None,
                profile.current_rank,
                profile.rank_division,
                profile.rr,
                profile.peak_rank,
                profile.current_act,
                profile.preferred_queue,
                json.dumps(profile.primary_agents),
                json.dumps(profile.secondary_agents),
                _ROLE_LIST_ADAPTER.dump_json(profile.preferred_roles).decode("utf-8"),
                profile.experience_level,
                profile.improvement_goals,
                profile.rank_source,
                profile.rank_verification_status,
                profile.rank_updated_at.isoformat(),
                profile.rr_provenance.model_dump_json(),
                profile.profile_provenance.model_dump_json(),
                profile.updated_at.isoformat(),
            ),
        )

    @staticmethod
    def _row_to_profile(row: object) -> PlayerCompetitiveProfile:
        return PlayerCompetitiveProfile(
            id=row["id"],
            riot_id=row["riot_id"],
            puuid=row["puuid"],
            region=row["region"],
            connection_state=row["connection_state"],
            account_verification_status=row["account_verification_status"],
            last_synced_at=(
                datetime.fromisoformat(row["last_synced_at"]) if row["last_synced_at"] else None
            ),
            current_rank=row["current_rank"],
            rank_division=row["rank_division"],
            rr=row["rr"],
            peak_rank=row["peak_rank"],
            current_act=row["current_act"],
            preferred_queue=row["preferred_queue"],
            primary_agents=json.loads(row["primary_agents_json"]),
            secondary_agents=json.loads(row["secondary_agents_json"]),
            preferred_roles=_ROLE_LIST_ADAPTER.validate_json(row["preferred_roles_json"]),
            experience_level=row["experience_level"],
            improvement_goals=row["improvement_goals"],
            rank_source=row["rank_source"],
            rank_verification_status=row["rank_verification_status"],
            rank_updated_at=datetime.fromisoformat(row["rank_updated_at"]),
            rr_provenance=DataProvenance.model_validate_json(row["rr_provenance_json"]),
            profile_provenance=DataProvenance.model_validate_json(row["profile_provenance_json"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )


class RiotMatchRepository:
    """Persistence for Riot matches, sync history logs, and VAL-CONTENT-V1 cache."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def upsert_matches(self, records: list[RiotMatchRecord]) -> int:
        """Insert or update official match records; return count of newly inserted rows."""
        if not records:
            return 0
        added = 0
        with self._db.connect() as conn:
            existing = {
                row["match_id"]
                for row in conn.execute("SELECT match_id FROM riot_match_records;").fetchall()
            }
            for rec in records:
                if rec.match_id not in existing:
                    added += 1
                conn.execute(
                    """
                    INSERT INTO riot_match_records (
                        match_id, puuid, queue_id, is_ranked, season_id, map_id, map_name,
                        game_start_at, game_length_ms, rounds_played, team_won, agent_id,
                        agent_name, kills, deaths, assists, score, headshots, bodyshots,
                        legshots, damage_dealt, ability_casts_json, competitive_tier,
                        source, raw_coverage_note, round_stats_json, synced_at
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?
                    )
                    ON CONFLICT(match_id) DO UPDATE SET
                        queue_id = excluded.queue_id,
                        map_name = excluded.map_name,
                        agent_name = excluded.agent_name,
                        score = excluded.score,
                        headshots = excluded.headshots,
                        bodyshots = excluded.bodyshots,
                        legshots = excluded.legshots,
                        damage_dealt = excluded.damage_dealt,
                        ability_casts_json = excluded.ability_casts_json,
                        competitive_tier = excluded.competitive_tier,
                        synced_at = excluded.synced_at;
                    """,
                    (
                        rec.match_id,
                        rec.puuid,
                        rec.queue_id,
                        1 if rec.is_ranked else 0,
                        rec.season_id,
                        rec.map_id,
                        rec.map_name,
                        rec.game_start_at.isoformat(),
                        rec.game_length_ms,
                        rec.rounds_played,
                        None if rec.team_won is None else (1 if rec.team_won else 0),
                        rec.agent_id,
                        rec.agent_name,
                        rec.kills,
                        rec.deaths,
                        rec.assists,
                        rec.score,
                        rec.headshots,
                        rec.bodyshots,
                        rec.legshots,
                        rec.damage_dealt,
                        json.dumps(rec.ability_casts),
                        rec.competitive_tier,
                        rec.source,
                        rec.raw_coverage_note,
                        rec.round_stats_json,
                        rec.synced_at.isoformat(),
                    ),
                )
        return added

    def list_matches(
        self,
        *,
        puuid: str | None = None,
        queue_id: str | None = None,
        limit: int = 200,
    ) -> list[RiotMatchRecord]:
        clauses: list[str] = []
        params: list[object] = []
        if puuid:
            clauses.append("puuid = ?")
            params.append(puuid)
        if queue_id and queue_id != "all":
            clauses.append("queue_id = ?")
            params.append(queue_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._db.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM riot_match_records
                {where_sql}
                ORDER BY game_start_at DESC
                LIMIT ?;
                """,
                tuple(params),
            ).fetchall()
        return [
            RiotMatchRecord(
                match_id=row["match_id"],
                puuid=row["puuid"],
                queue_id=row["queue_id"],
                is_ranked=bool(row["is_ranked"]),
                season_id=row["season_id"],
                map_id=row["map_id"],
                map_name=row["map_name"],
                game_start_at=datetime.fromisoformat(row["game_start_at"]),
                game_length_ms=int(row["game_length_ms"]),
                rounds_played=int(row["rounds_played"]),
                team_won=None if row["team_won"] is None else bool(row["team_won"]),
                agent_id=row["agent_id"],
                agent_name=row["agent_name"],
                kills=int(row["kills"]),
                deaths=int(row["deaths"]),
                assists=int(row["assists"]),
                score=row["score"],
                headshots=row["headshots"],
                bodyshots=row["bodyshots"],
                legshots=row["legshots"],
                damage_dealt=row["damage_dealt"],
                ability_casts=json.loads(row["ability_casts_json"]),
                competitive_tier=row["competitive_tier"],
                source=row["source"],
                raw_coverage_note=row["raw_coverage_note"],
                round_stats_json=row["round_stats_json"],
                synced_at=datetime.fromisoformat(row["synced_at"]),
            )
            for row in rows
        ]

    def get_known_match_ids(self, puuid: str | None = None) -> set[str]:
        with self._db.connect() as conn:
            if puuid:
                rows = conn.execute(
                    "SELECT match_id FROM riot_match_records WHERE puuid = ?;",
                    (puuid,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT match_id FROM riot_match_records;").fetchall()
        return {str(row["match_id"]) for row in rows}

    def add_sync_log(self, entry: RiotSyncLogEntry) -> RiotSyncLogEntry:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO riot_sync_history (
                    id, started_at, finished_at, status, matches_added, detail_message, error_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    entry.id,
                    entry.started_at.isoformat(),
                    entry.finished_at.isoformat() if entry.finished_at else None,
                    entry.status,
                    entry.matches_added,
                    entry.detail_message,
                    entry.error_code,
                ),
            )
        return entry

    def list_sync_logs(self, limit: int = 20) -> list[RiotSyncLogEntry]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM riot_sync_history ORDER BY started_at DESC LIMIT ?;",
                (limit,),
            ).fetchall()
        return [
            RiotSyncLogEntry(
                id=row["id"],
                started_at=datetime.fromisoformat(row["started_at"]),
                finished_at=(
                    datetime.fromisoformat(row["finished_at"]) if row["finished_at"] else None
                ),
                status=row["status"],
                matches_added=int(row["matches_added"]),
                detail_message=row["detail_message"],
                error_code=row["error_code"],
            )
            for row in rows
        ]

    def save_content_cache(self, entry: ContentCacheEntry) -> ContentCacheEntry:
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO riot_content_cache (cache_key, version, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    version = excluded.version,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at;
                """,
                (
                    entry.cache_key,
                    entry.version,
                    entry.payload_json,
                    entry.updated_at.isoformat(),
                ),
            )
        return entry

    def get_content_cache(self, cache_key: str) -> ContentCacheEntry | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM riot_content_cache WHERE cache_key = ?;",
                (cache_key,),
            ).fetchone()
        if row is None:
            return None
        return ContentCacheEntry(
            cache_key=row["cache_key"],
            version=row["version"],
            payload_json=row["payload_json"],
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def purge_imported_riot_data(self) -> int:
        """Delete all imported Riot match records, sync logs, and Riot-verified rank entries."""
        with self._db.connect() as conn:
            cur_matches = conn.execute("DELETE FROM riot_match_records;")
            conn.execute("DELETE FROM riot_sync_history;")
            conn.execute("DELETE FROM rank_history WHERE source = 'official_riot';")
        return int(cur_matches.rowcount)
