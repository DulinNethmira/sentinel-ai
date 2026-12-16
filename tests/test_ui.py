"""PySide6 / pytest-qt tests for navigation, layout, persistence, and honest data gating."""

from __future__ import annotations

from pathlib import Path

from keyring.errors import KeyringError, PasswordDeleteError
from PySide6.QtWidgets import QApplication

from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.persistence import (
    AnalysisRepository,
    CoachingRecommendation,
    DatabaseManager,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerSkillSnapshot,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    RoundSummary,
    SkillScores,
    TokenUsageSummary,
)
from sentinel_ai.ui import AppController, SentinelMainWindow
from sentinel_ai.ui.pages import (
    AISettingsPage,
    CoachingCentrePage,
    CompetitiveProfilePage,
    DashboardPage,
    MatchAnalysisPage,
    MatchHistoryPage,
    PlayerProfilePage,
    RecordingStudioPage,
)
from sentinel_ai.ui.theme import build_stylesheet


class _MemoryKeyring:
    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def get_password(self, service_name: str, username: str) -> str | None:
        return self._store.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self._store[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        key = (service_name, username)
        if key not in self._store:
            raise PasswordDeleteError("missing")
        del self._store[key]


class _BrokenKeyring:
    def get_password(self, service_name: str, username: str) -> str | None:
        raise KeyringError("unavailable")

    def set_password(self, service_name: str, username: str, password: str) -> None:
        raise KeyringError("unavailable")

    def delete_password(self, service_name: str, username: str) -> None:
        raise KeyringError("unavailable")


def _build_controller(tmp_path: Path, *, broken_keyring: bool = False) -> AppController:
    paths = AppPaths.from_root(tmp_path / "SentinelRoot")
    paths.ensure_directories()
    settings_store = SettingsStore(paths.settings_path)
    settings_store.save(settings_store.load())
    db = DatabaseManager(paths.database_path)
    db.initialize()
    ProfileRepository(db).get_or_create_profile()
    creds = CredentialManager(
        service_name="TEST_SENTINEL_UI",
        backend=_BrokenKeyring() if broken_keyring else _MemoryKeyring(),
    )
    return AppController(
        paths=paths,
        settings_store=settings_store,
        credentials=creds,
        database=db,
    )


def test_main_window_seven_section_navigation_and_empty_states(qtbot, tmp_path: Path) -> None:
    app = QApplication.instance()
    assert app is not None
    app.setStyleSheet(build_stylesheet())

    controller = _build_controller(tmp_path)
    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)
    window.show()

    expected_sections = [
        ("dashboard", "Dashboard"),
        ("recording_studio", "Recording Studio"),
        ("match_analysis", "Match Analysis"),
        ("coaching_centre", "Coaching Centre"),
        ("player_profile", "Player Profile"),
        ("match_history", "Match History"),
        ("ai_settings", "AI Settings"),
    ]
    for key, title in expected_sections:
        window.navigate_to(key)
        assert window.current_section() == key
        assert window.header_title.text() == title

    # Verify Dashboard never fabricates stats on empty DB and labels coaching score honestly
    dash = window._pages["dashboard"]
    assert isinstance(dash, DashboardPage)
    assert dash.kpi_matches.value_label.text() == "0"
    assert dash.kpi_score.value_label.text() == "No data yet"
    assert "Not an official VALORANT rank" in dash.kpi_score.caption_label.text()

    # Verify Player Profile shows "No supporting data" when 0 matches exist
    profile_page = window._pages["player_profile"]
    assert isinstance(profile_page, PlayerProfilePage)
    assert profile_page.kpi_overall.value_label.text() == "No supporting data"
    for bar in profile_page.dim_bars.values():
        assert bar.score_label.text() == "No supporting data"

    window.close()


def test_settings_and_profile_persistence_via_ui(qtbot, tmp_path: Path) -> None:
    controller = _build_controller(tmp_path)
    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)

    # Update AI Settings via UI controls and save
    ai_page = window._pages["ai_settings"]
    assert isinstance(ai_page, AISettingsPage)
    ai_page.api_key_input.setText("AIzaUnitTestKey12345678901234567")
    ai_page._on_save_api_key()
    assert controller.has_api_key() is True

    idx_neon = ai_page.analysis_model_combo.findData("gemini-4-neon")
    ai_page.analysis_model_combo.setCurrentIndex(idx_neon)
    ai_page.speed_slider.setValue(125)
    ai_page.volume_slider.setValue(60)
    ai_page.local_only_chk.setChecked(True)
    ai_page._on_save_settings()

    reloaded = SettingsStore(controller.paths.settings_path).load()
    assert reloaded.analysis_model == "gemini-4-neon"
    assert reloaded.speaking_speed == 1.25
    assert reloaded.audio_volume == 60
    assert reloaded.local_only_mode is True

    # Update Player Profile identity via UI and verify persistence
    prof_page = window._pages["player_profile"]
    assert isinstance(prof_page, PlayerProfilePage)
    prof_page.tag_input.setText("SentinelTester#NA1")
    prof_page.agents_input.setText("Omen, Cypher")
    prof_page._role_checks["Controller"].setChecked(True)
    prof_page._on_save_identity()

    persisted_profile = ProfileRepository(controller.database).get_or_create_profile()
    assert persisted_profile.player_tag == "SentinelTester#NA1"
    assert persisted_profile.favorite_agents == ["Omen", "Cypher"]
    assert "Controller" in persisted_profile.primary_roles

    window.close()


def test_populated_report_renders_across_analysis_coaching_history_and_profile(
    qtbot, tmp_path: Path
) -> None:
    controller = _build_controller(tmp_path)

    rec = RecordingRepository(controller.database).create(
        RecordingSession(
            title="Bind Ranked Omen",
            file_path=str(tmp_path / "bind.mp4"),
            source_name="Primary Display",
            quality_preset="balanced",
            duration_seconds=1500.0,
            width=1920,
            height=1080,
            fps=30,
            file_size_bytes=420_000_000,
            status="analyzed",
        )
    )
    report = AnalysisRepository(controller.database).save_report(
        MatchAnalysisReport(
            recording_id=rec.id,
            model_used="gemini-4-hydrogen",
            map_name="Bind",
            agent_name="Omen",
            agent_role="Controller",
            match_outcome="win",
            scoreline="13-9",
            overall_rating=76.5,
            executive_summary="Controlled Hookah pressure and timely Paranoia support.",
            mechanical_summary="Consistent headshot height on short-range angles.",
            tactical_summary="Good retake timing; one late flank watch on Round 14.",
            economy_summary="Clean bonus conversion and disciplined eco saves.",
            skill_scores=SkillScores(
                crosshair_placement=78.0,
                duel_mechanics=74.0,
                positioning=75.0,
                utility_usage=80.0,
                economy_management=82.0,
                map_awareness=70.0,
            ),
            round_summaries=[
                RoundSummary(
                    round_number=14,
                    side="defense",
                    buy_type="full_buy",
                    outcome="lost",
                    key_events="Late rotation from A Lamps left B Elbow uncontested.",
                    notable_mistake_codes=["TAC_LATE_ROTATE"],
                )
            ],
            mistakes=[
                MistakeEvidence(
                    round_number=14,
                    timestamp_seconds=842.0,
                    category="awareness",
                    mistake_code="TAC_LATE_ROTATE",
                    title="Delayed rotation after B Garden contact",
                    severity="medium",
                    visual_evidence="Minimap showed 3 attackers on B Long for 8 seconds.",
                    impact_explanation="Arrived after spike plant with no smoke cover.",
                    corrective_action="Rotate via CT immediately once B anchor calls 3+.",
                )
            ],
            recommendations=[
                CoachingRecommendation(
                    priority=1,
                    title="Trigger earlier CT rotations on 3-player site calls",
                    category="awareness",
                    drill_or_habit="Glance at minimap every 3 seconds when anchoring off-site.",
                    expected_impact="Faster retake timing with full utility.",
                    related_timestamps=[842.0],
                )
            ],
            spoken_script="Nice win on Bind. Let's tighten up your rotation speed.",
            token_usage=TokenUsageSummary(
                input_tokens=20000, output_tokens=900, total_tokens=20900
            ),
        )
    )
    ProfileRepository(controller.database).add_skill_snapshot(
        PlayerSkillSnapshot(report_id=report.id, scores=report.skill_scores)
    )

    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)

    dash = window._pages["dashboard"]
    assert isinstance(dash, DashboardPage)
    assert dash.kpi_matches.value_label.text() == "1"
    assert "76.5" in dash.kpi_score.value_label.text()

    hist = window._pages["match_history"]
    assert isinstance(hist, MatchHistoryPage)
    assert hist.table.rowCount() == 1

    analysis = window._pages["match_analysis"]
    assert isinstance(analysis, MatchAnalysisPage)
    analysis.select_recording(rec.id)
    assert "Bind" in analysis.rep_title_lbl.text()
    assert analysis.rounds_table.rowCount() == 1

    coach = window._pages["coaching_centre"]
    assert isinstance(coach, CoachingCentrePage)
    coach.select_report(report.id)
    coach._on_import_match_drills()
    assert len(controller.list_training_items()) == 1

    studio = window._pages["recording_studio"]
    assert isinstance(studio, RecordingStudioPage)
    assert studio.display_combo.count() >= 1

    # Verify Coaching Centre Q&A persists report-grounded answers in SQLite
    with qtbot.waitSignal(controller.data_changed, timeout=5000):
        coach._ask_question("Why did Round 14 fail?")
    qa_entries = controller.list_qa_for_report(report.id)
    assert len(qa_entries) == 1
    assert "Delayed rotation" in qa_entries[0].answer

    window.close()


def test_import_recording_and_active_recording_guard(qtbot, tmp_path: Path) -> None:
    import cv2
    import numpy as np

    controller = _build_controller(tmp_path)
    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)

    sample_mp4 = tmp_path / "external_vod.mp4"
    writer = cv2.VideoWriter(
        str(sample_mp4), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (320, 180)
    )
    frame = np.zeros((180, 320, 3), dtype=np.uint8)
    for _ in range(10):
        writer.write(frame)
    writer.release()

    with qtbot.waitSignal(controller.data_changed, timeout=8000):
        controller.import_recording_async(sample_mp4)

    imported = controller.list_recordings()
    assert len(imported) == 1
    assert imported[0].width == 320
    assert imported[0].height == 180

    # Importing a corrupted file must emit an error toast and not add a DB row
    bad_mp4 = tmp_path / "corrupted.mp4"
    bad_mp4.write_bytes(b"corrupted-video-bytes")
    with qtbot.waitSignal(controller.toast_requested, timeout=5000) as toast_sig:
        controller.import_recording_async(bad_mp4)
    assert toast_sig.args[0] == "error"
    assert len(controller.list_recordings()) == 1

    window.close()


def test_orphaned_recording_recovery_and_studio_controls(qtbot, tmp_path: Path) -> None:
    import cv2
    import numpy as np

    controller = _build_controller(tmp_path)
    rec_dir = controller.get_recordings_dir()

    # Create an orphaned 'recording' session with a valid partial video file
    orphan_final = rec_dir / "orphan_salvage.mp4"
    orphan_part = rec_dir / ".orphan_salvage.part.mp4"
    writer = cv2.VideoWriter(
        str(orphan_part), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (320, 180)
    )
    frame = np.zeros((180, 320, 3), dtype=np.uint8)
    for _ in range(15):
        writer.write(frame)
    writer.release()

    salvage_session = RecordingRepository(controller.database).create(
        RecordingSession(
            title="Interrupted Match",
            file_path=str(orphan_final),
            source_name="Primary Display",
            quality_preset="balanced",
            width=320,
            height=180,
            fps=30,
            status="recording",
        )
    )
    missing_session = RecordingRepository(controller.database).create(
        RecordingSession(
            title="Missing Match",
            file_path=str(rec_dir / "missing.mp4"),
            source_name="Primary Display",
            quality_preset="balanced",
            width=1920,
            height=1080,
            fps=60,
            status="recording",
        )
    )

    recovered_count = controller.recover_interrupted_sessions()
    assert recovered_count == 1
    reloaded_salvage = controller.recordings_repo.get(salvage_session.id)
    assert reloaded_salvage is not None
    assert reloaded_salvage.status == "recorded"
    assert reloaded_salvage.ended_at is not None

    reloaded_missing = controller.recordings_repo.get(missing_session.id)
    assert reloaded_missing is not None
    assert reloaded_missing.status == "failed"

    # Verify Recording Studio controls work without any Gemini API key
    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)
    studio = window._pages["recording_studio"]
    assert isinstance(studio, RecordingStudioPage)
    assert controller.has_api_key() is False

    idx_custom = studio.quality_combo.findData("custom")
    studio.quality_combo.setCurrentIndex(idx_custom)
    studio.bitrate_spin.setValue(14000)
    studio.sys_audio_chk.setChecked(False)
    saved = controller.get_settings()
    assert saved.quality_preset == "custom"
    assert saved.video_bitrate_kbps == 14000
    assert saved.capture_audio is False

    window.close()


def test_match_analysis_page_runs_pipeline_and_displays_rich_sections(
    qtbot, tmp_path: Path
) -> None:
    from types import SimpleNamespace

    import cv2
    import numpy as np

    from sentinel_ai.gemini import GeminiMatchAnalysisPayload, GeminiMistakeItem
    from sentinel_ai.persistence import ImportantTimestamp, ObservableEvent, StructuredFinding

    controller = _build_controller(tmp_path)
    video_path = controller.get_recordings_dir() / "ui_analysis_sample.mp4"
    writer = cv2.VideoWriter(
        str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (640, 360)
    )
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    for _ in range(45):
        writer.write(frame)
    writer.release()

    payload = GeminiMatchAnalysisPayload(
        map_name="Ascent",
        map_confidence=0.92,
        agent_name="Omen",
        agent_role="Controller",
        agent_confidence=0.95,
        match_outcome="loss",
        scoreline="11-13",
        overall_rating=71.0,
        executive_summary="Solid smokes, but mid peeks lacked utility.",
        mechanical_summary="Head-level crosshair placement.",
        tactical_summary="Paranoia held too long.",
        economy_summary="Round 4 force-buy delayed rifles.",
        round_summaries=[
            RoundSummary(
                round_number=4,
                side="defense",
                buy_type="half_buy",
                outcome="lost",
                key_events="Forced Sheriff while teammates saved.",
                notable_mistake_codes=["ECON_DESYNC_BUY"],
            )
        ],
        important_timestamps=[
            ImportantTimestamp(
                timestamp_seconds=0.8,
                label="Mid Peek",
                event_type="engagement",
                summary="Swung Mid Link.",
            )
        ],
        observable_events=[
            ObservableEvent(
                timestamp_seconds=0.5,
                observation="Minimap ping on Catwalk.",
                evidence="Authorized minimap icon.",
                evidence_source="minimap_indicator",
                confidence=0.88,
            ),
            ObservableEvent(
                timestamp_seconds=0.8,
                observation="Enemy swung Mid Link.",
                evidence="Visible on screen.",
                evidence_source="screen_visual",
                confidence=0.91,
            ),
        ],
        positive_decisions=[
            StructuredFinding(
                timestamp_seconds=0.3,
                category="utility",
                observation="One-way smoke A Main.",
                evidence="HUD charge spent.",
                why_it_matters="Slowed push.",
                confidence=0.9,
                suggested_improvement="Maintain timing.",
                evidence_source="screen_visual",
            )
        ],
        mistakes=[
            GeminiMistakeItem(
                round_number=4,
                timestamp_seconds=0.8,
                category="utility",
                mistake_code="TAC_DRY_PEEK",
                title="Dry-peeked Mid Link",
                severity="high",
                evidence_source="hud_readout",
                confidence=0.89,
                visual_evidence="Paranoia available on HUD.",
                impact_explanation="Opening death.",
                corrective_action="Flash before swinging.",
            )
        ],
    )

    class _LocalMockSDK:
        class _Files:
            def upload(self, *, file: str, config: dict | None = None):
                del file, config
                return SimpleNamespace(
                    name="files/ui_mock",
                    uri="https://generativelanguage.googleapis.com/v1beta/files/ui_mock",
                    mime_type="video/mp4",
                    state=SimpleNamespace(name="ACTIVE"),
                )

            def get(self, *, name: str):
                return SimpleNamespace(
                    name=name,
                    uri="https://generativelanguage.googleapis.com/v1beta/files/ui_mock",
                    mime_type="video/mp4",
                    state=SimpleNamespace(name="ACTIVE"),
                )

            def delete(self, *, name: str):
                return SimpleNamespace(name=name)

        class _Interactions:
            def create(self, **kwargs):
                del kwargs
                return SimpleNamespace(
                    id="int_ui_1",
                    status="completed",
                    output_text=payload.model_dump_json(),
                    usage=SimpleNamespace(
                        total_input_tokens=5000,
                        total_output_tokens=400,
                        total_thought_tokens=100,
                        total_tokens=5500,
                    ),
                )

        files = _Files()
        interactions = _Interactions()

    rec = controller.recordings_repo.create(
        RecordingSession(
            title="UI Pipeline Sample",
            file_path=str(video_path),
            source_name="Primary Display",
            quality_preset="balanced",
            duration_seconds=1.5,
            width=640,
            height=360,
            fps=30,
            file_size_bytes=video_path.stat().st_size,
            status="recorded",
        )
    )

    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)
    analysis_page = window._pages["match_analysis"]
    assert isinstance(analysis_page, MatchAnalysisPage)
    analysis_page.select_recording(rec.id)

    with qtbot.waitSignal(controller.analysis_completed, timeout=10000):
        controller.request_post_match_analysis_async(rec.id, client_override=_LocalMockSDK())

    assert "Ascent" in analysis_page.rep_title_lbl.text()
    assert "Map 92%" in analysis_page.rep_conf_badge.text()
    assert analysis_page.events_table.rowCount() == 2
    assert analysis_page.rounds_table.rowCount() == 1

    # Verify Coaching Centre 6-part review, knowledge library notes, and reference doc import
    coach_page = window._pages["coaching_centre"]
    assert isinstance(coach_page, CoachingCentrePage)
    coach_page.select_report(controller.list_reports()[0].id)
    assert "Ascent" in coach_page.coach_overview_lbl.text()

    coach_page.note_title_input.setText("Omen One-Way Check")
    coach_page.note_content_input.setPlainText("Drop A Main smoke at 1:38.")
    coach_page._on_save_note()

    ref_doc = tmp_path / "ascent_playbook.md"
    ref_doc.write_text(
        "# Ascent Defaults\nControl Mid Top before splitting Market.", encoding="utf-8"
    )
    imported = controller.import_knowledge_document(ref_doc, "attack_strategies")
    assert imported is not None
    assert len(controller.list_knowledge_entries()) == 2

    # Verify Competitive Profile navigation, default honest unranked state, and manual editor
    window.navigate_to("competitive_profile")
    assert window.current_section() == "competitive_profile"
    comp_page = window._pages["competitive_profile"]
    assert isinstance(comp_page, CompetitiveProfilePage)
    assert comp_page.kpi_curr_rank.value_label.text() == "Unranked"
    assert "User-Provided" in comp_page.rank_verify_badge.text()

    comp_page._set_combo_data(comp_page.rank_combo, "Diamond")
    comp_page._set_combo_data(comp_page.div_combo, 2)
    comp_page.agents_input.setText("Jett, Sova")
    comp_page.goals_input.setText("Tighten angle isolation on Ascent")
    comp_page._on_save_manual_profile()
    assert comp_page.kpi_curr_rank.value_label.text() == "Diamond 2"
    assert "Platinum & Diamond" in comp_page.cal_bracket_badge.text()

    # Clicking Connect Riot without a backend URL cleanly updates state to unconfigured
    comp_page._on_connect_riot()
    assert controller.get_competitive_profile().connection_state == "credentials_not_configured"
    assert "Credentials Not Configured" in comp_page.connection_badge.text()

    window.close()


def test_prompt9_accessibility_loading_and_media_release(qtbot, tmp_path: Path) -> None:
    controller = _build_controller(tmp_path)
    window = SentinelMainWindow(controller)
    qtbot.addWidget(window)

    # Every sidebar navigation button exposes accessible name & tooltip
    for key, btn in window.sidebar._buttons.items():
        assert btn.accessibleName(), f"Missing accessibleName on nav button {key}"
        assert btn.toolTip(), f"Missing toolTip on nav button {key}"

    # LoadingBanner starts/stops animated indicator cleanly
    window.loading_banner.set_loading(True, "Uploading gameplay clips...")
    assert window.loading_banner._pulse_timer.isActive()
    assert "Uploading gameplay clips" in window.loading_banner.label.text()
    window.loading_banner.set_loading(False)
    assert not window.loading_banner._pulse_timer.isActive()

    # VideoTimelineWidget releases active media handle safely
    analysis_page = window._pages["match_analysis"]
    assert isinstance(analysis_page, MatchAnalysisPage)
    analysis_page.timeline_widget.release_media()
    assert analysis_page.timeline_widget._loaded_path == ""
    assert analysis_page.timeline_widget.time_lbl.text() == "00:00 / 00:00"

    window.close()
