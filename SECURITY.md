# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in **SENTINEL AI** (such as credential leakage, unsafe subprocess invocation, SQL injection, path traversal, or dependency vulnerabilities):

1. **Do not** open a public GitHub issue with exploit details or sensitive logs.
2. Open a private security advisory on GitHub (**Security → Advisories → Report a vulnerability**) or contact the repository owner directly.
3. Include clear reproduction steps, affected component paths, and potential impact.

## Credential & Data Handling Rules

Contributors and users must never publish or commit:

- **API keys or secrets:** Google Gemini API keys must be stored exclusively in **Windows Credential Manager** (via `sentinel_ai.config.CredentialManager`) or local non-tracked environment variables during development. Never hardcode keys in source code, tests, screenshots, or documentation.
- **Private gameplay media:** Do not commit `.mp4`, `.mkv`, `.wav`, or other personal match recordings/audio assets.
- **Local user databases or reports:** Never commit `.db`, `.sqlite`, `.log`, or personal player profile exports.

## Gameplay Integrity Boundary

SENTINEL AI is strictly a **post-match** recording and review tool. Pull requests that introduce process memory inspection, DLL injection, game hooks, automated input, or live in-match tactical overlays will be rejected.
