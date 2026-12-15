"""Typed SQLite repositories for recordings, reports, audio assets, and player profile."""

from __future__ import annotations

import json
from datetime import datetime

from pydantic import TypeAdapter

from sentinel_ai.persistence.database import DatabaseManager
from sentinel_ai.persistence.models import (
    AgentRole,
    CoachingAudioAsset,
    CoachingRecommendation,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerProfile,
    PlayerSkillSnapshot,
    RecordingSession,
    RecordingStatus,
    RecurringWeakness,
    RoundSummary,
    SkillScores,
    TokenUsageSummary,
    utc_now,
)

_ROUND_LIST_ADAPTER = TypeAdapter(list[RoundSummary])
_REC_LIST_ADAPTER = TypeAdapter(list[CoachingRecommendation])
_WEAKNESS_LIST_ADAPTER = TypeAdapter(list[RecurringWeakness])
_ROLE_LIST_ADAPTER = TypeAdapter(list[AgentRole])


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
                    status, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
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
    ) -> None:
        with self._db.connect() as conn:
            if status is None:
                conn.execute(
                    """
                    UPDATE recordings
                    SET duration_seconds = ?, width = ?, height = ?, fps = ?,
                        file_size_bytes = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (
                        duration_seconds,
                        width,
                        height,
                        fps,
                        file_size_bytes,
                        utc_now().isoformat(),
                        recording_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE recordings
                    SET duration_seconds = ?, width = ?, height = ?, fps = ?,
                        file_size_bytes = ?, status = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (
                        duration_seconds,
                        width,
                        height,
                        fps,
                        file_size_bytes,
                        status,
                        utc_now().isoformat(),
                        recording_id,
                    ),
                )

    def delete(self, recording_id: str) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM recordings WHERE id = ?;", (recording_id,))
        return cur.rowcount > 0

    @staticmethod
    def _row_to_model(row: object) -> RecordingSession:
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
                    id, recording_id, model_used, map_name, agent_name, agent_role,
                    match_outcome, scoreline, overall_rating,
                    executive_summary, mechanical_summary, tactical_summary, economy_summary,
                    skill_scores_json, round_summaries_json, recommendations_json,
                    spoken_script, token_usage_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    stored_report.id,
                    stored_report.recording_id,
                    stored_report.model_used,
                    stored_report.map_name,
                    stored_report.agent_name,
                    stored_report.agent_role,
                    stored_report.match_outcome,
                    stored_report.scoreline,
                    stored_report.overall_rating,
                    stored_report.executive_summary,
                    stored_report.mechanical_summary,
                    stored_report.tactical_summary,
                    stored_report.economy_summary,
                    stored_report.skill_scores.model_dump_json(),
                    _ROUND_LIST_ADAPTER.dump_json(stored_report.round_summaries).decode("utf-8"),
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
                        thumbnail_path
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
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
        mistakes = [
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
                thumbnail_path=m["thumbnail_path"],
            )
            for m in mistake_rows
        ]
        return MatchAnalysisReport(
            id=row["id"],
            recording_id=row["recording_id"],
            model_used=row["model_used"],
            map_name=row["map_name"],
            agent_name=row["agent_name"],
            agent_role=row["agent_role"],
            match_outcome=row["match_outcome"],
            scoreline=row["scoreline"],
            overall_rating=row["overall_rating"],
            executive_summary=row["executive_summary"],
            mechanical_summary=row["mechanical_summary"],
            tactical_summary=row["tactical_summary"],
            economy_summary=row["economy_summary"],
            skill_scores=SkillScores.model_validate_json(row["skill_scores_json"]),
            round_summaries=_ROUND_LIST_ADAPTER.validate_json(row["round_summaries_json"]),
            mistakes=mistakes,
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
