"""Riot Games official API provider interface, RSO client flow, and sync service."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sentinel_ai.config import CredentialManager
from sentinel_ai.persistence.models import (
    ContentCacheEntry,
    DataProvenance,
    PlayerCompetitiveProfile,
    RankHistoryEntry,
    RiotConnectionState,
    RiotMatchRecord,
    RiotRegionCode,
    RiotSyncLogEntry,
    utc_now,
)
from sentinel_ai.persistence.repositories import (
    CompetitiveProfileRepository,
    RiotMatchRepository,
)
from sentinel_ai.riot.constants import RIOT_POLICY_NOTICE, decode_competitive_tier
from sentinel_ai.riot.parsers import (
    ContentCatalog,
    LeaderboardEntry,
    MatchlistEntry,
    RiotAccountIdentity,
    RiotPayloadError,
    parse_account_me,
    parse_content_catalog,
    parse_leaderboard_for_player,
    parse_match_dto,
    parse_matchlist,
)

logger = logging.getLogger("sentinel_ai.riot.provider")


class RiotProviderError(RuntimeError):
    """Base exception carrying a normalized RiotConnectionState."""

    def __init__(
        self,
        message: str,
        *,
        state: RiotConnectionState = "sync_failed",
        status_code: int | None = None,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.state = state
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True, slots=True)
class RiotOAuthTokens:
    """Authorized OAuth token bundle stored encrypted in Windows Credential Manager."""

    access_token: str
    refresh_token: str = ""
    token_type: str = "Bearer"
    expires_at: datetime | None = None
    scope: str = "openid offline_access"

    def is_expired(self, *, now: datetime | None = None) -> bool:
        if self.expires_at is None:
            return False
        ref = now or utc_now()
        exp = self.expires_at if self.expires_at.tzinfo else self.expires_at.replace(tzinfo=UTC)
        return ref >= exp

    def to_json(self) -> str:
        return json.dumps(
            {
                "access_token": self.access_token,
                "refresh_token": self.refresh_token,
                "token_type": self.token_type,
                "expires_at": self.expires_at.isoformat() if self.expires_at else None,
                "scope": self.scope,
            }
        )

    @classmethod
    def from_json(cls, raw: str) -> RiotOAuthTokens:
        data = json.loads(raw)
        if not isinstance(data, dict) or not data.get("access_token"):
            raise RiotPayloadError("Invalid stored Riot OAuth token bundle.")
        exp_raw = data.get("expires_at")
        return cls(
            access_token=str(data["access_token"]),
            refresh_token=str(data.get("refresh_token") or ""),
            token_type=str(data.get("token_type") or "Bearer"),
            expires_at=datetime.fromisoformat(exp_raw) if exp_raw else None,
            scope=str(data.get("scope") or "openid"),
        )


@dataclass(frozen=True, slots=True)
class SyncSummary:
    """Outcome summary returned after a Riot synchronization run."""

    profile: PlayerCompetitiveProfile
    matches_added: int
    total_matches: int
    message: str


class RiotDataProvider(Protocol):
    """Abstract interface decoupling desktop UI from Riot backend transport."""

    def get_authorize_url(self, *, state: str, redirect_uri: str) -> str: ...

    def exchange_authorization_code(
        self,
        *,
        code: str,
        redirect_uri: str,
    ) -> RiotOAuthTokens: ...

    def get_account_me(
        self,
        *,
        access_token: str,
        region: RiotRegionCode,
    ) -> RiotAccountIdentity: ...

    def get_content(self, *, region: RiotRegionCode, locale: str = "en-US") -> ContentCatalog: ...

    def get_matchlist(
        self,
        *,
        puuid: str,
        region: RiotRegionCode,
    ) -> list[MatchlistEntry]: ...

    def get_match(
        self,
        *,
        match_id: str,
        player_puuid: str,
        region: RiotRegionCode,
        catalog: ContentCatalog | None = None,
    ) -> RiotMatchRecord: ...

    def get_act_leaderboard_entry(
        self,
        *,
        act_id: str,
        player_puuid: str,
        region: RiotRegionCode,
    ) -> LeaderboardEntry | None: ...


class BackendBrokerRiotProvider:
    """Riot provider delegating all keys and RSO client secrets to an authorized backend."""

    def __init__(self, backend_base_url: str | None, *, timeout_seconds: float = 15.0) -> None:
        self._base_url = (backend_base_url or "").strip().rstrip("/")
        self._timeout = timeout_seconds

    def _require_backend(self) -> str:
        if not self._base_url:
            raise RiotProviderError(
                "No authorized SENTINEL Riot Auth Backend URL is configured. "
                + RIOT_POLICY_NOTICE,
                state="credentials_not_configured",
            )
        return self._base_url

    def get_authorize_url(self, *, state: str, redirect_uri: str) -> str:
        base = self._require_backend()
        data = self._request_json(
            f"{base}/oauth/authorize-url",
            params={"state": state, "redirect_uri": redirect_uri},
        )
        url = str(data.get("authorize_url") or "").strip()
        if not url.startswith("https://auth.riotgames.com/"):
            raise RiotProviderError(
                "Backend returned invalid Riot Sign On authorization URL.",
                state="riot_approval_required",
            )
        return url

    def exchange_authorization_code(
        self,
        *,
        code: str,
        redirect_uri: str,
    ) -> RiotOAuthTokens:
        if not code.strip():
            raise RiotProviderError("Authorization code must not be empty.", state="sync_failed")
        base = self._require_backend()
        data = self._request_json(
            f"{base}/oauth/exchange",
            method="POST",
            body={"code": code.strip(), "redirect_uri": redirect_uri},
        )
        token = str(data.get("access_token") or "").strip()
        if not token:
            raise RiotProviderError(
                "Invalid OAuth response: missing access_token.",
                state="auth_expired",
            )
        expires_in = int(data.get("expires_in") or 3600)
        return RiotOAuthTokens(
            access_token=token,
            refresh_token=str(data.get("refresh_token") or ""),
            expires_at=utc_now() + timedelta(seconds=expires_in),
            scope=str(data.get("scope") or "openid"),
        )

    def get_account_me(
        self,
        *,
        access_token: str,
        region: RiotRegionCode,
    ) -> RiotAccountIdentity:
        base = self._require_backend()
        payload = self._request_json(
            f"{base}/riot/account/me",
            params={"region": region},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        try:
            return parse_account_me(payload)
        except RiotPayloadError as exc:
            raise RiotProviderError(str(exc), state="sync_failed") from exc

    def get_content(self, *, region: RiotRegionCode, locale: str = "en-US") -> ContentCatalog:
        base = self._require_backend()
        payload = self._request_json(
            f"{base}/val/content",
            params={"region": region, "locale": locale},
        )
        try:
            return parse_content_catalog(payload)
        except RiotPayloadError as exc:
            raise RiotProviderError(str(exc), state="sync_failed") from exc

    def get_matchlist(
        self,
        *,
        puuid: str,
        region: RiotRegionCode,
    ) -> list[MatchlistEntry]:
        base = self._require_backend()
        payload = self._request_json(
            f"{base}/val/matchlist/{urllib.parse.quote(puuid)}",
            params={"region": region},
        )
        try:
            return parse_matchlist(payload)
        except RiotPayloadError as exc:
            raise RiotProviderError(str(exc), state="sync_failed") from exc

    def get_match(
        self,
        *,
        match_id: str,
        player_puuid: str,
        region: RiotRegionCode,
        catalog: ContentCatalog | None = None,
    ) -> RiotMatchRecord:
        base = self._require_backend()
        payload = self._request_json(
            f"{base}/val/match/{urllib.parse.quote(match_id)}",
            params={"region": region},
        )
        try:
            return parse_match_dto(payload, player_puuid, catalog=catalog)
        except RiotPayloadError as exc:
            raise RiotProviderError(str(exc), state="sync_failed") from exc

    def get_act_leaderboard_entry(
        self,
        *,
        act_id: str,
        player_puuid: str,
        region: RiotRegionCode,
    ) -> LeaderboardEntry | None:
        base = self._require_backend()
        payload = self._request_json(
            f"{base}/val/ranked/leaderboard/{urllib.parse.quote(act_id)}",
            params={"region": region},
        )
        try:
            return parse_leaderboard_for_player(payload, player_puuid)
        except RiotPayloadError as exc:
            raise RiotProviderError(str(exc), state="sync_failed") from exc

    def _request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        target_url = url
        if params:
            target_url = f"{url}?{urllib.parse.urlencode(params)}"
        req_headers = {"Accept": "application/json", **(headers or {})}
        data_bytes: bytes | None = None
        if body is not None:
            data_bytes = json.dumps(body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"

        req = urllib.request.Request(
            target_url,
            data=data_bytes,
            headers=req_headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw) if raw else {}
                if not isinstance(parsed, dict):
                    raise RiotProviderError("Expected JSON object from Riot broker.")
                return parsed
        except urllib.error.HTTPError as exc:
            code = exc.code
            retry_hdr = exc.headers.get("Retry-After") if exc.headers else None
            retry_sec = int(retry_hdr) if retry_hdr and retry_hdr.isdigit() else None
            if code == 401:
                raise RiotProviderError(
                    "Riot Sign On authorization expired or is invalid. Reconnect your account.",
                    state="auth_expired",
                    status_code=code,
                ) from exc
            if code == 403:
                raise RiotProviderError(
                    "Riot Production API approval is required for this endpoint (HTTP 403).",
                    state="riot_approval_required",
                    status_code=code,
                ) from exc
            if code == 429:
                wait_msg = f" Retry after {retry_sec}s." if retry_sec else ""
                raise RiotProviderError(
                    f"Riot API rate limit reached (HTTP 429).{wait_msg}",
                    state="sync_failed",
                    status_code=code,
                    retry_after_seconds=retry_sec,
                ) from exc
            if code == 501:
                raise RiotProviderError(
                    "Backend Riot credentials or RSO client are not configured (HTTP 501).",
                    state="credentials_not_configured",
                    status_code=code,
                ) from exc
            raise RiotProviderError(
                f"Riot integration service returned HTTP {code}.",
                state="sync_failed",
                status_code=code,
            ) from exc
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
            raise RiotProviderError(
                f"Unable to reach Riot integration service: {exc}",
                state="sync_failed",
            ) from exc


class RiotSyncService:
    """High-level coordinator managing OAuth state, sync caching, and account purge."""

    def __init__(
        self,
        *,
        comp_repo: CompetitiveProfileRepository,
        match_repo: RiotMatchRepository,
        credentials: CredentialManager,
        provider: RiotDataProvider,
    ) -> None:
        self._comp_repo = comp_repo
        self._match_repo = match_repo
        self._credentials = credentials
        self._provider = provider

    def begin_oauth_connect(
        self,
        *,
        state_token: str,
        redirect_uri: str = "http://127.0.0.1:48921/callback",
    ) -> str:
        """Obtain the external browser RSO authorization URL without asking for passwords."""
        profile = self._comp_repo.get_or_create()
        self._comp_repo.save(profile.model_copy(update={"connection_state": "connecting"}))
        try:
            return self._provider.get_authorize_url(state=state_token, redirect_uri=redirect_uri)
        except RiotProviderError as exc:
            self._comp_repo.save(profile.model_copy(update={"connection_state": exc.state}))
            raise

    def complete_oauth_and_sync(
        self,
        *,
        code: str,
        expected_state: str,
        received_state: str,
        redirect_uri: str = "http://127.0.0.1:48921/callback",
        region: RiotRegionCode | None = None,
        is_recording_active: bool = False,
        max_matches_per_sync: int = 15,
    ) -> SyncSummary:
        """Validate OAuth state, exchange authorization code, store tokens, and sync matches."""
        if not expected_state or received_state != expected_state:
            raise RiotProviderError(
                "Invalid OAuth state parameter in callback response.",
                state="sync_failed",
            )
        profile = self._comp_repo.get_or_create()
        target_region = region or profile.region
        try:
            tokens = self._provider.exchange_authorization_code(
                code=code,
                redirect_uri=redirect_uri,
            )
            self._credentials.set_riot_oauth_tokens(tokens.to_json())
            identity = self._provider.get_account_me(
                access_token=tokens.access_token,
                region=target_region,
            )
        except RiotProviderError as exc:
            self._comp_repo.save(profile.model_copy(update={"connection_state": exc.state}))
            self._match_repo.add_sync_log(
                RiotSyncLogEntry(
                    finished_at=utc_now(),
                    status="auth_required" if exc.state == "auth_expired" else "failed",
                    detail_message=str(exc),
                    error_code=str(exc.status_code or exc.state),
                )
            )
            raise

        connected_profile = self._comp_repo.save(
            profile.model_copy(
                update={
                    "riot_id": identity.riot_id,
                    "puuid": identity.puuid,
                    "region": target_region,
                    "connection_state": "connected",
                    "account_verification_status": "verified",
                    "profile_provenance": DataProvenance(
                        source="official_riot",
                        verification_status="verified",
                        note="Verified via official Riot Sign On (/riot/account/v1/accounts/me).",
                    ),
                }
            )
        )
        return self.sync_account_data(
            is_recording_active=is_recording_active,
            max_matches_per_sync=max_matches_per_sync,
            profile_override=connected_profile,
        )

    def sync_account_data(
        self,
        *,
        is_recording_active: bool = False,
        max_matches_per_sync: int = 15,
        profile_override: PlayerCompetitiveProfile | None = None,
    ) -> SyncSummary:
        """Synchronize cached content, new matches, and Act leaderboard data asynchronously."""
        profile = profile_override or self._comp_repo.get_or_create()
        started = utc_now()

        if is_recording_active:
            msg = "Synchronization paused while a match recording is active."
            self._match_repo.add_sync_log(
                RiotSyncLogEntry(
                    started_at=started,
                    finished_at=utc_now(),
                    status="blocked_recording",
                    detail_message=msg,
                    error_code="recording_active",
                )
            )
            raise RiotProviderError(msg, state=profile.connection_state)

        raw_tokens = self._credentials.get_riot_oauth_tokens()
        if not raw_tokens:
            next_state: RiotConnectionState = (
                "not_connected"
                if profile.connection_state in ("not_connected", "disconnected")
                else "auth_expired"
            )
            self._comp_repo.save(profile.model_copy(update={"connection_state": next_state}))
            raise RiotProviderError(
                "No active Riot authorization token found. Connect your Riot Account first.",
                state=next_state,
            )

        try:
            tokens = RiotOAuthTokens.from_json(raw_tokens)
        except (json.JSONDecodeError, RiotPayloadError) as exc:
            self._credentials.delete_riot_oauth_tokens()
            self._comp_repo.save(profile.model_copy(update={"connection_state": "auth_expired"}))
            raise RiotProviderError(
                "Stored Riot authorization token was invalid; please reconnect.",
                state="auth_expired",
            ) from exc

        if tokens.is_expired():
            self._comp_repo.save(profile.model_copy(update={"connection_state": "auth_expired"}))
            self._match_repo.add_sync_log(
                RiotSyncLogEntry(
                    started_at=started,
                    finished_at=utc_now(),
                    status="auth_required",
                    detail_message="Riot OAuth access token expired.",
                    error_code="auth_expired",
                )
            )
            raise RiotProviderError(
                "Riot OAuth authorization has expired. Please reconnect.",
                state="auth_expired",
            )

        try:
            identity = self._provider.get_account_me(
                access_token=tokens.access_token,
                region=profile.region,
            )
            catalog = self._load_or_refresh_content(profile.region)
            matchlist = self._provider.get_matchlist(puuid=identity.puuid, region=profile.region)

            known_ids = self._match_repo.get_known_match_ids(identity.puuid)
            new_records: list[RiotMatchRecord] = []
            for entry in matchlist:
                if entry.match_id in known_ids:
                    continue
                if len(new_records) >= max_matches_per_sync:
                    break
                record = self._provider.get_match(
                    match_id=entry.match_id,
                    player_puuid=identity.puuid,
                    region=profile.region,
                    catalog=catalog,
                )
                new_records.append(record)

            added = self._match_repo.upsert_matches(new_records)
            updated_profile = self._refresh_official_rank_fields(
                profile=profile,
                identity=identity,
                catalog=catalog,
                new_records=new_records,
            )
            total = len(self._match_repo.list_matches(puuid=identity.puuid, limit=1000))
            msg = (
                f"Synchronized {added} new match(es); {total} official match(es) cached."
                if matchlist
                else "Connected to Riot Account; 0 recent matches returned in window."
            )
            self._match_repo.add_sync_log(
                RiotSyncLogEntry(
                    started_at=started,
                    finished_at=utc_now(),
                    status="success",
                    matches_added=added,
                    detail_message=msg,
                )
            )
            return SyncSummary(
                profile=updated_profile,
                matches_added=added,
                total_matches=total,
                message=msg,
            )
        except RiotProviderError as exc:
            self._comp_repo.save(profile.model_copy(update={"connection_state": exc.state}))
            self._match_repo.add_sync_log(
                RiotSyncLogEntry(
                    started_at=started,
                    finished_at=utc_now(),
                    status="auth_required" if exc.state == "auth_expired" else "failed",
                    detail_message=str(exc),
                    error_code=str(exc.status_code or exc.state),
                )
            )
            raise

    def disconnect_account(self, *, purge_imported_data: bool = True) -> PlayerCompetitiveProfile:
        """Clear OAuth tokens and optionally purge all imported Riot account/match records."""
        self._credentials.delete_riot_oauth_tokens()
        removed_matches = self._match_repo.purge_imported_riot_data() if purge_imported_data else 0
        profile = self._comp_repo.get_or_create()

        updates: dict[str, Any] = {
            "riot_id": None,
            "puuid": None,
            "connection_state": "disconnected",
            "account_verification_status": "unverified",
            "last_synced_at": None if purge_imported_data else profile.last_synced_at,
            "profile_provenance": DataProvenance(
                source="user_provided",
                verification_status="unverified",
                note=(
                    f"Riot account disconnected; purged {removed_matches} imported match record(s)."
                    if purge_imported_data
                    else "Riot account disconnected."
                ),
            ),
        }
        if profile.rank_source == "official_riot":
            updates.update(
                {
                    "current_rank": "Unranked",
                    "rank_division": None,
                    "rr": None,
                    "rank_source": "user_provided",
                    "rank_verification_status": "unverified",
                    "rr_provenance": DataProvenance(
                        source="user_provided",
                        verification_status="unverified",
                        note="Cleared after Riot account disconnection.",
                    ),
                }
            )
        return self._comp_repo.save(profile.model_copy(update=updates))

    def _load_or_refresh_content(self, region: RiotRegionCode) -> ContentCatalog:
        cache_key = f"val_content_{region}"
        cached = self._match_repo.get_content_cache(cache_key)
        if cached is not None:
            age = utc_now() - (
                cached.updated_at
                if cached.updated_at.tzinfo
                else cached.updated_at.replace(tzinfo=UTC)
            )
            if age < timedelta(hours=12):
                try:
                    return parse_content_catalog(json.loads(cached.payload_json))
                except (json.JSONDecodeError, RiotPayloadError):
                    pass
        catalog = self._provider.get_content(region=region)
        raw_payload = {
            "version": catalog.version,
            "characters": [
                {"id": cid, "name": name} for cid, name in catalog.agents_by_id.items()
            ],
            "maps": [
                {"id": mid, "name": name, "assetPath": ""}
                for mid, name in catalog.maps_by_id.items()
            ],
            "acts": list(catalog.acts_by_id.values()),
        }
        self._match_repo.save_content_cache(
            ContentCacheEntry(
                cache_key=cache_key,
                version=catalog.version,
                payload_json=json.dumps(raw_payload),
            )
        )
        return catalog

    def _refresh_official_rank_fields(
        self,
        *,
        profile: PlayerCompetitiveProfile,
        identity: RiotAccountIdentity,
        catalog: ContentCatalog,
        new_records: list[RiotMatchRecord],
    ) -> PlayerCompetitiveProfile:
        now = utc_now()
        updates: dict[str, Any] = {
            "riot_id": identity.riot_id,
            "puuid": identity.puuid,
            "connection_state": "connected",
            "account_verification_status": "verified",
            "last_synced_at": now,
            "current_act": catalog.active_act_name or profile.current_act,
        }

        # Check documented match competitiveTier from the latest ranked match (never fabricates RR)
        all_matches = self._match_repo.list_matches(puuid=identity.puuid, limit=25)
        ranked_matches = [m for m in all_matches if m.is_ranked]
        tier_decoded = None
        if ranked_matches and ranked_matches[0].competitive_tier is not None:
            tier_decoded = decode_competitive_tier(ranked_matches[0].competitive_tier)

        leaderboard_entry: LeaderboardEntry | None = None
        if catalog.active_act_id:
            try:
                leaderboard_entry = self._provider.get_act_leaderboard_entry(
                    act_id=catalog.active_act_id,
                    player_puuid=identity.puuid,
                    region=profile.region,
                )
            except RiotProviderError as exc:
                logger.info("Leaderboard lookup skipped/unavailable: %s", exc)

        if leaderboard_entry is not None:
            tier_label = "Radiant" if leaderboard_entry.leaderboard_rank <= 500 else "Immortal"
            if tier_decoded is not None:
                tier_label = tier_decoded[0]
                div_val = tier_decoded[1]
            else:
                div_val = None
            updates.update(
                {
                    "current_rank": tier_label,
                    "rank_division": div_val,
                    "rr": leaderboard_entry.ranked_rating,
                    "rank_source": "official_riot",
                    "rank_verification_status": "verified",
                    "rank_updated_at": now,
                    "rr_provenance": DataProvenance(
                        source="official_riot",
                        verification_status="verified",
                        last_updated_at=now,
                        note=(
                            "VAL-RANKED-V1 Act leaderboard "
                            f"(#{leaderboard_entry.leaderboard_rank})."
                        ),
                    ),
                }
            )
            self._comp_repo.add_rank_history(
                RankHistoryEntry(
                    rank_tier=tier_label,
                    rank_division=div_val,
                    rr=leaderboard_entry.ranked_rating,
                    season_label=catalog.active_act_name,
                    source="official_riot",
                    verification_status="verified",
                    note="Synced from VAL-RANKED-V1 leaderboard.",
                )
            )
        elif tier_decoded is not None:
            updates.update(
                {
                    "current_rank": tier_decoded[0],
                    "rank_division": tier_decoded[1],
                    "rr": None,  # RR is NOT exposed for non-leaderboard players in VAL-MATCH-V1
                    "rank_source": "official_riot",
                    "rank_verification_status": "verified",
                    "rank_updated_at": now,
                    "rr_provenance": DataProvenance(
                        source="official_riot",
                        verification_status="unverified",
                        last_updated_at=now,
                        note=(
                            "Exact RR is not returned by VAL-MATCH-V1 outside Act leaderboards."
                        ),
                    ),
                }
            )
            self._comp_repo.add_rank_history(
                RankHistoryEntry(
                    rank_tier=tier_decoded[0],
                    rank_division=tier_decoded[1],
                    rr=None,
                    season_label=catalog.active_act_name,
                    source="official_riot",
                    verification_status="verified",
                    note="Derived from latest official VAL-MATCH-V1 competitiveTier.",
                )
            )
        elif new_records:
            updates["last_synced_at"] = now

        return self._comp_repo.save(profile.model_copy(update=updates))
