"""Tests for Riot integration architecture, career stats, rank-adaptive coaching, and fallbacks."""

from __future__ import annotations

import urllib.error
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from sentinel_ai.analysis.prompts import (
    build_analysis_prompt,
    build_analysis_system_instruction,
)
from sentinel_ai.coaching import (
    CoachingEngine,
    CompetitiveContextEngine,
    get_rank_group_profile,
)
from sentinel_ai.config import CredentialManager
from sentinel_ai.persistence import (
    AnalysisRepository,
    CoachingWorkspaceRepository,
    CompetitiveProfileRepository,
    DatabaseManager,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerCompetitiveProfile,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    RiotMatchRepository,
    SkillScores,
)
from sentinel_ai.preprocessing.pipeline import (
    GameplaySegment,
    PreprocessedMedia,
)
from sentinel_ai.profile import CareerStatsCalculator
from sentinel_ai.recording import VideoMetadata
from sentinel_ai.riot import (
    BackendBrokerRiotProvider,
    RiotAccountIdentity,
    RiotBackendRelay,
    RiotOAuthTokens,
    RiotProviderError,
    RiotSyncService,
    ServerRiotSecrets,
    parse_content_catalog,
    parse_leaderboard_for_player,
    parse_match_dto,
)


class _MemKeyring:
    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def get_password(self, service_name: str, username: str) -> str | None:
        return self._store.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self._store[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        self._store.pop((service_name, username), None)


class _FakeRiotProvider:
    """In-memory RiotDataProvider mock returning documented DTO structures."""

    def __init__(self, *, on_leaderboard: bool = False, partial_match: bool = False) -> None:
        self.on_leaderboard = on_leaderboard
        self.partial_match = partial_match
        self.match_fetch_calls = 0

    def get_authorize_url(self, *, state: str, redirect_uri: str) -> str:
        return (
            "https://auth.riotgames.com/authorize?"
            f"client_id=test&state={state}&redirect_uri={redirect_uri}"
        )

    def exchange_authorization_code(self, *, code: str, redirect_uri: str) -> RiotOAuthTokens:
        return RiotOAuthTokens(
            access_token="mock-rso-access-token",
            refresh_token="mock-rso-refresh",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

    def get_account_me(self, *, access_token: str, region: str) -> RiotAccountIdentity:
        return RiotAccountIdentity(puuid="P" * 78, game_name="TenzTester", tag_line="NA1")

    def get_content(self, *, region: str, locale: str = "en-US"):  # type: ignore[no-untyped-def]
        return parse_content_catalog(
            {
                "version": "9.10",
                "characters": [
                    {"id": "add6443a-41bd-e414-f6ad-e58d267f4e95", "name": "Jett"},
                    {"id": "8e253930-4c05-31dd-1b6c-968525494517", "name": "Omen"},
                ],
                "maps": [
                    {
                        "id": "ascent-id",
                        "name": "Ascent",
                        "assetPath": "/Game/Maps/Ascent/Ascent",
                    }
                ],
                "acts": [
                    {
                        "id": "act-e9-3",
                        "name": "Episode 9 Act 3",
                        "type": "act",
                        "isActive": True,
                    }
                ],
            }
        )

    def get_matchlist(self, *, puuid: str, region: str):  # type: ignore[no-untyped-def]
        from sentinel_ai.riot import parse_matchlist

        return parse_matchlist(
            {
                "puuid": puuid,
                "history": [
                    {
                        "matchId": "match-comp-1",
                        "gameStartTimeMillis": 1730000000000,
                        "queueId": "competitive",
                    },
                    {
                        "matchId": "match-unrated-1",
                        "gameStartTimeMillis": 1729900000000,
                        "queueId": "unrated",
                    },
                ],
            }
        )

    def get_match(self, *, match_id: str, player_puuid: str, region: str, catalog=None):  # type: ignore[no-untyped-def]
        self.match_fetch_calls += 1
        is_comp = match_id == "match-comp-1"
        payload: dict[str, Any] = {
            "matchInfo": {
                "matchId": match_id,
                "mapId": "/Game/Maps/Ascent/Ascent",
                "gameLengthMillis": 1950000,
                "gameStartMillis": 1730000000000 if is_comp else 1729900000000,
                "queueId": "competitive" if is_comp else "unrated",
                "isRanked": is_comp,
                "seasonId": "act-e9-3",
            },
            "players": [
                {
                    "puuid": player_puuid,
                    "teamId": "Blue",
                    "characterId": (
                        "add6443a-41bd-e414-f6ad-e58d267f4e95"
                        if is_comp
                        else "8e253930-4c05-31dd-1b6c-968525494517"
                    ),
                    "competitiveTier": 24 if self.on_leaderboard else 19,  # Imm 1 or Dia 2
                    "stats": {
                        "score": 5200 if is_comp else 4100,
                        "roundsPlayed": 22,
                        "kills": 20 if is_comp else 16,
                        "deaths": 14 if is_comp else 16,
                        "assists": 5,
                        "abilityCasts": {"grenadeCasts": 12, "ultimateCasts": 3},
                    },
                }
            ],
            "teams": [{"teamId": "Blue", "won": is_comp}],
        }
        if not self.partial_match:
            payload["roundResults"] = [
                {
                    "roundNum": 0,
                    "winningTeam": "Blue",
                    "playerStats": [
                        {
                            "puuid": player_puuid,
                            "score": 250,
                            "kills": [{}],
                            "damage": [
                                {"headshots": 2, "bodyshots": 3, "legshots": 1, "damage": 160}
                            ],
                        }
                    ],
                }
            ]
        return parse_match_dto(payload, player_puuid, catalog=catalog)

    def get_act_leaderboard_entry(self, *, act_id: str, player_puuid: str, region: str):  # type: ignore[no-untyped-def]
        if not self.on_leaderboard:
            return None
        return parse_leaderboard_for_player(
            {
                "actId": act_id,
                "players": [
                    {
                        "puuid": player_puuid,
                        "gameName": "TenzTester",
                        "tagLine": "NA1",
                        "leaderboardRank": 320,
                        "rankedRating": 412,
                        "numberOfWins": 64,
                    }
                ],
            },
            player_puuid,
        )


def test_riot_error_states_missing_config_approval_expired_rate_limit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = DatabaseManager(tmp_path / "riot_err.db")
    db.initialize()
    comp_repo = CompetitiveProfileRepository(db)
    match_repo = RiotMatchRepository(db)
    creds = CredentialManager(service_name="TEST_RIOT_ERR", backend=_MemKeyring())

    # 1. Missing Riot backend configuration -> credentials_not_configured
    unconfigured = BackendBrokerRiotProvider(None)
    with pytest.raises(RiotProviderError) as exc_cfg:
        unconfigured.get_authorize_url(state="s1", redirect_uri="http://127.0.0.1/cb")
    assert exc_cfg.value.state == "credentials_not_configured"

    # 2. HTTP 403 -> riot_approval_required, 401 -> auth_expired, 429 -> rate limit Retry-After
    configured = BackendBrokerRiotProvider("https://riot-broker.example.invalid")
    for status, expected_state in (
        (403, "riot_approval_required"),
        (401, "auth_expired"),
        (429, "sync_failed"),
    ):

        def _raise_http(*_args: object, _s: int = status, **_kwargs: object) -> object:
            hdrs = Message()
            if _s == 429:
                hdrs["Retry-After"] = "12"
            raise urllib.error.HTTPError("https://x", _s, "err", hdrs, None)

        monkeypatch.setattr(urllib.request, "urlopen", _raise_http)
        with pytest.raises(RiotProviderError) as exc_http:
            configured.get_matchlist(puuid="p", region="ap")
        assert exc_http.value.state == expected_state
        if status == 429:
            assert exc_http.value.retry_after_seconds == 12

    # 3. Invalid OAuth state check & Expired stored token handling
    sync = RiotSyncService(
        comp_repo=comp_repo,
        match_repo=match_repo,
        credentials=creds,
        provider=_FakeRiotProvider(),
    )
    with pytest.raises(RiotProviderError) as exc_state:
        sync.complete_oauth_and_sync(
            code="auth-code",
            expected_state="expected-1",
            received_state="tampered-2",
        )
    assert exc_state.value.state == "sync_failed"

    expired = RiotOAuthTokens(
        access_token="expired-tok",
        expires_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    creds.set_riot_oauth_tokens(expired.to_json())
    with pytest.raises(RiotProviderError) as exc_exp:
        sync.sync_account_data()
    assert exc_exp.value.state == "auth_expired"
    assert comp_repo.get_or_create().connection_state == "auth_expired"


def test_riot_connected_sync_caching_partial_data_block_during_recording_and_purge(
    tmp_path: Path,
) -> None:
    db = DatabaseManager(tmp_path / "riot_ok.db")
    db.initialize()
    comp_repo = CompetitiveProfileRepository(db)
    match_repo = RiotMatchRepository(db)
    creds = CredentialManager(service_name="TEST_RIOT_OK", backend=_MemKeyring())

    # Simulate partial matches (no roundResults shot/damage telemetry) & non-leaderboard Diamond 2
    provider = _FakeRiotProvider(on_leaderboard=False, partial_match=True)
    sync = RiotSyncService(
        comp_repo=comp_repo,
        match_repo=match_repo,
        credentials=creds,
        provider=provider,
    )

    url = sync.begin_oauth_connect(state_token="state-xyz")
    assert url.startswith("https://auth.riotgames.com/authorize")

    summary = sync.complete_oauth_and_sync(
        code="good-code",
        expected_state="state-xyz",
        received_state="state-xyz",
    )
    assert summary.matches_added == 2
    assert summary.profile.connection_state == "connected"
    assert summary.profile.riot_id == "TenzTester#NA1"
    assert summary.profile.current_rank == "Diamond"
    assert summary.profile.rank_division == 2
    assert summary.profile.rr is None  # Never fabricated when outside leaderboard!
    assert summary.profile.rank_verification_status == "verified"
    assert provider.match_fetch_calls == 2

    # Second sync must use SQLite match cache and NOT re-fetch already cached matches
    summary2 = sync.sync_account_data()
    assert summary2.matches_added == 0
    assert provider.match_fetch_calls == 2

    # Partial match data must leave HS% and ADR as None, and separate queues!
    calc = CareerStatsCalculator()
    all_matches = match_repo.list_matches()
    comp_stats = calc.compute(riot_matches=all_matches, ai_reports=[], queue_filter="competitive")
    unrated_stats = calc.compute(riot_matches=all_matches, ai_reports=[], queue_filter="unrated")
    assert comp_stats.sample_count == 1
    assert comp_stats.wins == 1 and comp_stats.losses == 0
    assert comp_stats.acs == pytest.approx(round(5200 / 22, 1))
    assert comp_stats.hs_percent is None
    assert comp_stats.adr is None
    assert unrated_stats.sample_count == 1
    assert unrated_stats.losses == 1

    # Sync is strictly blocked while gameplay recording is active
    with pytest.raises(RiotProviderError):
        sync.sync_account_data(is_recording_active=True)
    assert match_repo.list_sync_logs()[0].status == "blocked_recording"

    # Disconnecting clears keyring tokens + purges imported Riot matches cleanly
    disconnected = sync.disconnect_account(purge_imported_data=True)
    assert disconnected.connection_state == "disconnected"
    assert disconnected.riot_id is None
    assert creds.get_riot_oauth_tokens() is None
    assert match_repo.list_matches() == []


def test_rank_adaptive_coaching_across_three_rank_profiles_and_no_riot_fallback(
    tmp_path: Path,
) -> None:
    db = DatabaseManager(tmp_path / "adaptive.db")
    db.initialize()
    rec_repo = RecordingRepository(db)
    analysis_repo = AnalysisRepository(db)
    profile_repo = ProfileRepository(db)
    ws_repo = CoachingWorkspaceRepository(db)
    comp_repo = CompetitiveProfileRepository(db)
    riot_repo = RiotMatchRepository(db)

    # Confirm default state never copies the prompt's Diamond example
    default_comp = comp_repo.get_or_create()
    assert default_comp.current_rank == "Unranked"
    assert default_comp.connection_state == "not_connected"

    rec = rec_repo.create(
        RecordingSession(title="Ascent Comp", file_path=str(tmp_path / "m.mp4"), source_name="D1")
    )
    report = analysis_repo.save_report(
        MatchAnalysisReport(
            recording_id=rec.id,
            model_used="gemini-3.8-flash",
            map_name="Ascent",
            agent_name="Jett",
            agent_role="Duelist",
            scoreline="10-13",
            executive_summary=(
                "Aggressive entry created openings, but repeated wide clears gave up free picks."
            ),
            mechanical_summary="First-shot timing solid, over-exposed past A Main cover.",
            tactical_summary="Late mid-round spacing cost trade opportunities.",
            economy_summary="Team eco aligned well.",
            skill_scores=SkillScores(
                crosshair_placement=76.0,
                duel_mechanics=72.0,
                positioning=60.0,
                utility_usage=68.0,
                economy_management=78.0,
                map_awareness=65.0,
            ),
            mistakes=[
                MistakeEvidence(
                    timestamp_seconds=142.0,
                    category="mechanical",
                    mistake_code="MECH_WIDE_EXPOSE",
                    title="Wide Exposure on Choke",
                    severity="high",
                    evidence_source="screen_visual",
                    visual_evidence=(
                        "Stepped 3 meters past A Main corner, exposing to Tree and Heaven."
                    ),
                    impact_explanation="Allowed two defenders simultaneous line of sight.",
                    corrective_action="Step closer to cover and clear Tree before Heaven.",
                    confidence=0.91,
                )
            ],
        )
    )

    player_prof = profile_repo.get_or_create_profile()
    ctx_engine = CompetitiveContextEngine(
        comp_repo=comp_repo,
        riot_match_repo=riot_repo,
        profile_repo=profile_repo,
        analysis_repo=analysis_repo,
        workspace_repo=ws_repo,
    )
    coach = CoachingEngine()

    # Demonstrate distinct adaptive coaching across Bronze 2, Diamond 2, and Immortal 1
    outputs = {}
    for tier, div in (("Bronze", 2), ("Diamond", 2), ("Immortal", 1)):
        stale_time = datetime.now(UTC) - timedelta(days=45)
        sim_comp = PlayerCompetitiveProfile(
            current_rank=tier,
            rank_division=div,
            rank_source="user_provided",
            rank_verification_status="unverified",
            rank_updated_at=stale_time,
        )
        ctx = ctx_engine.build_context(profile_override=sim_comp)
        assert ctx.rank_staleness_warning is not None
        assert "weeks ago" in ctx.rank_staleness_warning
        assert "Small sample" in ctx.sample_reliability_note
        summary = coach.evaluate_match(report, player_prof, competitive_context=ctx)
        outputs[tier] = (ctx, summary)

        # Prompt builders embed the rank-adaptive reasoning hierarchy without leaking MMR
        sys_inst = build_analysis_system_instruction(ctx)
        media = PreprocessedMedia(
            recording_id=rec.id,
            source_path=tmp_path / "m.mp4",
            metadata=VideoMetadata(
                duration_seconds=60.0,
                width=1920,
                height=1080,
                fps=30,
                file_size_bytes=1024,
            ),
            upload_video_path=tmp_path / "m.mp4",
            created_proxy=False,
            segments=[GameplaySegment(0.0, 30.0, 0.8, "motion")],
            keyframes=[],
            clips=[],
        )
        user_prompt = build_analysis_prompt(
            session=rec, media=media, profile=player_prof, competitive_context=ctx
        )
        assert "Rank-Adaptive Reasoning Hierarchy" in sys_inst
        assert tier in user_prompt

    # Verify explanations & drill difficulty adapt meaningfully across the 3 simulated profiles
    bronze_card = outputs["Bronze"][1].top_weaknesses[0]
    diamond_card = outputs["Diamond"][1].top_weaknesses[0]
    immortal_card = outputs["Immortal"][1].top_weaknesses[0]

    assert "one corner at a time" in bronze_card.why_it_mattered.lower()
    assert "wide exposure" in diamond_card.why_it_mattered.lower()
    assert "angle isolation" in diamond_card.stronger_player_consideration.lower()
    assert "predictable rhythm" in immortal_card.why_it_mattered.lower()
    assert outputs["Bronze"][1].personalized_routines[0].difficulty == "Beginner"
    assert outputs["Diamond"][1].personalized_routines[0].difficulty == "Intermediate"
    assert outputs["Immortal"][1].personalized_routines[0].difficulty == "Advanced"
    assert get_rank_group_profile("Radiant").group_key == "radiant"


def test_riot_backend_relay_keeps_secrets_env_only() -> None:
    empty_relay = RiotBackendRelay(
        ServerRiotSecrets(riot_api_key="", rso_client_id="", rso_client_secret="")
    )
    code, payload = empty_relay.build_authorize_url(state="s1", redirect_uri="http://127.0.0.1/cb")
    assert code == 501
    assert "not configured" in payload["error"]

    code_val, _ = empty_relay.proxy_val_endpoint(shard="ap", path="/val/content/v1/contents")
    assert code_val == 501

    configured = RiotBackendRelay(
        ServerRiotSecrets(
            riot_api_key="RGAPI-placeholder-only",
            rso_client_id="client-id",
            rso_client_secret="client-secret",
        )
    )
    ok_code, ok_payload = configured.build_authorize_url(
        state="abc",
        redirect_uri="http://127.0.0.1/cb",
    )
    assert ok_code == 200
    assert ok_payload["authorize_url"].startswith("https://auth.riotgames.com/authorize?")


def test_rso_leaderboard_rank_and_match_record_storage(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "leader.db")
    db.initialize()
    comp_repo = CompetitiveProfileRepository(db)
    match_repo = RiotMatchRepository(db)
    creds = CredentialManager(service_name="TEST_LEADER", backend=_MemKeyring())

    sync = RiotSyncService(
        comp_repo=comp_repo,
        match_repo=match_repo,
        credentials=creds,
        provider=_FakeRiotProvider(on_leaderboard=True, partial_match=False),
    )
    summary = sync.complete_oauth_and_sync(
        code="code-123",
        expected_state="st1",
        received_state="st1",
    )
    assert summary.profile.current_rank == "Immortal"
    assert summary.profile.rr == 412
    assert summary.profile.rr_provenance.verification_status == "verified"

    calc = CareerStatsCalculator()
    stats = calc.compute(
        riot_matches=match_repo.list_matches(),
        ai_reports=[],
        queue_filter="competitive",
    )
    assert stats.hs_percent == pytest.approx(round((2 / 6) * 100.0, 1))
    assert stats.adr == pytest.approx(round(160 / 22, 1))
