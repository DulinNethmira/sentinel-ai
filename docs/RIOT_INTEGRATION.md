# Riot Account Integration & Competitive Profile Architecture

> **Important Status Notice:** Official VALORANT API access (`VAL-MATCH-V1`, `VAL-CONTENT-V1`, `VAL-RANKED-V1`) and Riot Sign On (RSO) **require an approved Riot Games Production Application** and authorized RSO OAuth client. Personal/development keys do **not** unlock VALORANT endpoints, private single-user applications are not approved under Riot policy, and live Riot account synchronization is **not active** without authorized credentials.

---

## 1. Security & Policy Boundaries

1. **No Client-Side Secrets:** The Windows desktop application (`SENTINEL AI`) never embeds or distributes `RIOT_API_KEY` or `RIOT_RSO_CLIENT_SECRET`.
2. **External Browser RSO Only:** OAuth authentication opens `https://auth.riotgames.com/authorize` in the user's system browser. SENTINEL AI never prompts for Riot passwords, never stores passwords or browser cookies, and never bypasses MFA.
3. **Explicit Player Opt-In & Purge:** Players opt in before linking and may disconnect at any time (`Disconnect & Purge Riot Data`), deleting Windows Credential Manager OAuth tokens (`riot_oauth_tokens`), `riot_match_records`, `riot_sync_history`, and official rank records.
4. **No Prohibited Features:** Hidden MMR calculation, unofficial ELO estimation, live match API polling, and pre-game opponent scouting are strictly prohibited and never implemented.
5. **Gameplay Protection:** API synchronization is blocked while any recording is active (`is_recording_active=True`).

---

## 2. Separately Deployable Auth Broker (`sentinel_ai.riot.backend_service`)

When approved credentials are obtained by the operator, deploy `sentinel_ai.riot.backend_service` on a controlled server with environment variables:

- `RIOT_API_KEY` — Approved Riot Production API key (`X-Riot-Token` header)
- `RIOT_RSO_CLIENT_ID` — Authorized RSO OAuth Client ID
- `RIOT_RSO_CLIENT_SECRET` — Authorized RSO OAuth Client Secret

Endpoints exposed by the broker (`BackendBrokerRiotProvider`):

| Broker Route | Official Riot Upstream Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET /oauth/authorize-url` | `https://auth.riotgames.com/authorize` | Generates state-protected RSO consent URL (`openid offline_access`) |
| `POST /oauth/exchange` | `https://auth.riotgames.com/token` | Server-side auth code -> Bearer token exchange |
| `GET /riot/account/me` | `{cluster}.api.riotgames.com/riot/account/v1/accounts/me` | Fetches authorized `puuid`, `gameName`, `tagLine` |
| `GET /val/content` | `{shard}.api.riotgames.com/val/content/v1/contents` | Versioned agents, maps, game modes, active Act metadata |
| `GET /val/matchlist/{puuid}` | `{shard}.api.riotgames.com/val/match/v1/matchlists/by-puuid/{puuid}` | Retrieves available match IDs in history window |
| `GET /val/match/{matchId}` | `{shard}.api.riotgames.com/val/match/v1/matches/{matchId}` | Match telemetry (`MatchDto`); cached locally to prevent redundant calls |
| `GET /val/ranked/leaderboard/{actId}` | `{shard}.api.riotgames.com/val/ranked/v1/leaderboards/by-act/{actId}` | Act Immortal/Radiant leaderboard lookup (never mistaken for general rank lookup) |

---

## 3. Data Provenance & Transparency Rules

Every competitive profile and career statistic explicitly records and displays its origin:

| Category | Example Fields | Provenance / Display Rules |
| :--- | :--- | :--- |
| **Official Riot Data** | `riot_id`, `puuid`, `rankedRating` (leaderboard only), `MatchDto` K/D/A & score | Marked `source="official_riot"`, `verification_status="verified"`. Unavailable fields remain `None` (e.g., RR outside leaderboards, HS%/ADR when `roundResults` lack damage breakdowns). |
| **Manually Entered Data** | Declared rank, division, optional RR, peak rank, preferred roles/agents, goals | Marked `source="user_provided"`, `verification_status="unverified"`. Includes staleness detection if untouched for 28+ days. |
| **Derived Statistics** | Win rate, K/D ratio, ACS, HS%, ADR, recent trend splits | Computed strictly per queue (`competitive` vs `unrated` vs `ai_visual_matches`) with documented formulas, sample counts, and date windows. |
| **AI-Generated Analysis** | Coaching scores (0–100), timestamps, mechanical/tactical critiques, calibrated drills | Labelled as application-generated metrics — never presented as official Riot rank or hidden MMR. |
