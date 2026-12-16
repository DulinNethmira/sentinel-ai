"""Separately deployable RSO OAuth + Riot Games API relay service.

Security boundaries:
- Runs strictly on a server controlled by the SENTINEL AI operator once Riot grants
  Production Application Approval and an RSO OAuth client.
- Reads ``RIOT_API_KEY``, ``RIOT_RSO_CLIENT_ID``, and ``RIOT_RSO_CLIENT_SECRET`` ONLY from
  server environment variables. Never bundle those secrets in the Windows desktop client.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from sentinel_ai.riot.constants import (
    ACCOUNT_ME_PATH,
    RIOT_SHARD_TO_CONTINENTAL,
    RSO_AUTHORIZE_URL,
    VAL_CONTENT_PATH,
    VAL_MATCH_BY_ID_PATH,
    VAL_MATCHLIST_BY_PUUID_PATH,
    VAL_RANKED_LEADERBOARD_BY_ACT_PATH,
)

RSO_TOKEN_URL = "https://auth.riotgames.com/token"


@dataclass(frozen=True, slots=True)
class ServerRiotSecrets:
    """Server-side credentials loaded strictly from OS environment variables."""

    riot_api_key: str
    rso_client_id: str
    rso_client_secret: str

    @classmethod
    def from_env(cls) -> ServerRiotSecrets:
        return cls(
            riot_api_key=os.environ.get("RIOT_API_KEY", "").strip(),
            rso_client_id=os.environ.get("RIOT_RSO_CLIENT_ID", "").strip(),
            rso_client_secret=os.environ.get("RIOT_RSO_CLIENT_SECRET", "").strip(),
        )

    def is_rso_configured(self) -> bool:
        return bool(self.rso_client_id and self.rso_client_secret)

    def is_val_api_configured(self) -> bool:
        return bool(self.riot_api_key)


class RiotBackendRelay:
    """Pure HTTP handler logic routing official RSO and VAL endpoints cleanly."""

    def __init__(self, secrets: ServerRiotSecrets) -> None:
        self._secrets = secrets

    def build_authorize_url(self, *, state: str, redirect_uri: str) -> tuple[int, dict[str, Any]]:
        if not self._secrets.is_rso_configured():
            return 501, {"error": "RSO client credentials are not configured on this backend."}
        query = urllib.parse.urlencode(
            {
                "client_id": self._secrets.rso_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid offline_access",
                "state": state,
            }
        )
        return 200, {"authorize_url": f"{RSO_AUTHORIZE_URL}?{query}"}

    def exchange_code(self, *, code: str, redirect_uri: str) -> tuple[int, dict[str, Any]]:
        if not self._secrets.is_rso_configured():
            return 501, {"error": "RSO client credentials are not configured on this backend."}
        basic = base64.b64encode(
            f"{self._secrets.rso_client_id}:{self._secrets.rso_client_secret}".encode()
        ).decode("ascii")
        form = urllib.parse.urlencode(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            RSO_TOKEN_URL,
            data=form,
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        return _relay_json(req)

    def proxy_account_me(self, *, bearer_token: str, region: str) -> tuple[int, dict[str, Any]]:
        cluster = RIOT_SHARD_TO_CONTINENTAL.get(region, "americas")  # type: ignore[arg-type]
        url = f"https://{cluster}.api.riotgames.com{ACCOUNT_ME_PATH}"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {bearer_token}"},
            method="GET",
        )
        return _relay_json(req)

    def proxy_val_endpoint(self, *, shard: str, path: str) -> tuple[int, dict[str, Any]]:
        if not self._secrets.is_val_api_configured():
            return 501, {"error": "RIOT_API_KEY (Production) is not configured on this backend."}
        safe_shard = shard if shard in RIOT_SHARD_TO_CONTINENTAL else "ap"
        url = f"https://{safe_shard}.api.riotgames.com{path}"
        req = urllib.request.Request(
            url,
            headers={"X-Riot-Token": self._secrets.riot_api_key},
            method="GET",
        )
        return _relay_json(req)


def _relay_json(req: urllib.request.Request) -> tuple[int, dict[str, Any]]:
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "{}")
            return resp.status, payload if isinstance(payload, dict) else {"data": payload}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, {"error": f"Upstream Riot API returned HTTP {exc.code}", "detail": body}
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        return 502, {"error": f"Upstream connection failure: {exc}"}


def create_server(host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    """Create a standalone WSGI/HTTP server for the Riot API broker."""
    relay = RiotBackendRelay(ServerRiotSecrets.from_env())

    class _Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            region = qs.get("region", ["ap"])[0]
            if parsed.path == "/health":
                self._send(
                    200,
                    {
                        "status": "ok",
                        "rso_configured": relay._secrets.is_rso_configured(),
                        "val_api_configured": relay._secrets.is_val_api_configured(),
                    },
                )
            elif parsed.path == "/oauth/authorize-url":
                code, data = relay.build_authorize_url(
                    state=qs.get("state", [""])[0],
                    redirect_uri=qs.get("redirect_uri", [""])[0],
                )
                self._send(code, data)
            elif parsed.path == "/riot/account/me":
                auth = self.headers.get("Authorization", "")
                token = auth.removeprefix("Bearer ").strip()
                code, data = relay.proxy_account_me(bearer_token=token, region=region)
                self._send(code, data)
            elif parsed.path == "/val/content":
                locale = qs.get("locale", ["en-US"])[0]
                path = f"{VAL_CONTENT_PATH}?locale={urllib.parse.quote(locale)}"
                code, data = relay.proxy_val_endpoint(shard=region, path=path)
                self._send(code, data)
            elif parsed.path.startswith("/val/matchlist/"):
                puuid = parsed.path.removeprefix("/val/matchlist/")
                code, data = relay.proxy_val_endpoint(
                    shard=region,
                    path=VAL_MATCHLIST_BY_PUUID_PATH.format(puuid=puuid),
                )
                self._send(code, data)
            elif parsed.path.startswith("/val/match/"):
                mid = parsed.path.removeprefix("/val/match/")
                code, data = relay.proxy_val_endpoint(
                    shard=region,
                    path=VAL_MATCH_BY_ID_PATH.format(matchId=mid),
                )
                self._send(code, data)
            elif parsed.path.startswith("/val/ranked/leaderboard/"):
                aid = parsed.path.removeprefix("/val/ranked/leaderboard/")
                code, data = relay.proxy_val_endpoint(
                    shard=region,
                    path=VAL_RANKED_LEADERBOARD_BY_ACT_PATH.format(actId=aid),
                )
                self._send(code, data)
            else:
                self._send(404, {"error": "Unknown route"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/oauth/exchange":
                self._send(404, {"error": "Unknown route"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            code, data = relay.exchange_code(
                code=str(body.get("code") or ""),
                redirect_uri=str(body.get("redirect_uri") or ""),
            )
            self._send(code, data)

        def log_message(self, format: str, *args: object) -> None:
            return

    return ThreadingHTTPServer((host, port), _Handler)
