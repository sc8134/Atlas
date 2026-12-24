# Security Policy

## Reporting a vulnerability

Report security issues **privately** by email to **sc81341@gmail.com**.

- Do not open a public issue for a suspected vulnerability.
- Include reproduction steps, affected Atlas version (see `CHANGELOG.md`),
  and the diagnostics bundle exported from the Status page
  (`GET /api/v1/diagnostics/export`), if the app still runs.
- Reports are triaged by the sole maintainer; please allow reasonable time
  for a response before any public disclosure.

## Supported versions

Atlas is a single-maintainer, proprietary project. Security fixes target the
latest tagged release only (currently the v0.11.0 line). Older tags do not
receive backported fixes; upgrade to the newest release instead.

## Threat posture

Atlas is a local, single-user desktop application. The intended deployment is
one Windows machine, one local user:

- The FastAPI service binds to `127.0.0.1` on a dynamic port and is protected
  by a session-cookie auth flow; it is not designed to be exposed to other
  hosts or networks.
- State is local: SQLite database, local download directory, local media
  library. No accounts, sync, or cloud backend exist yet (Phase 6 is planned
  but unbuilt).
- The AI chat runs the Phi-4 Mini model locally via llama-cpp-python; no API
  key is required. The optional Groq cloud fallback (`ATLAS_GROQ_API_KEY`
  environment variable) does send queries to an external API when configured.
- Engines are fetched over the network: FFmpeg downloads itself on first launch
  and the multi-gigabyte AI model downloads after installation. The inspect
  endpoint (`POST /api/v1/search/inspect`) validates URLs server-side —
  http/https schemes only, with private, loopback, and link-local targets
  rejected — so the service must not be used to fetch internal addresses.
- Remaining hardening work (installer code signing, resource ceilings, crash
  and restart guarantees) is tracked in
  [`docs/hardening-maturity-plan.md`](docs/hardening-maturity-plan.md).

No additional security features are promised beyond what the code and the
hardening plan document.
