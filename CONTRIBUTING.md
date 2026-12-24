# Contributing to Atlas

Atlas is a **proprietary, closed project**. It is not an open-source project
and outside contributions are not accepted as of right.

## Licensing stance

The entire repository is covered by the `LICENSE` file at the repo root:

- Copyright (c) 2026 Sagar RC (sc81341@gmail.com). All rights reserved.
- Copying, modifying, building, testing, benchmarking, distributing,
  sublicensing, selling, or creating derivative works requires the copyright
  holder's **prior written permission**.

In practice this means you may read the code and file bug reports, but you may
not modify, test, build, or redistribute it (including forks, patched builds,
or derived tools) without written permission first.

## Requesting permission

Email **sc81341@gmail.com** and include:

1. Who you are and the context (personal use, review, evaluation, licensing).
2. Exactly what you want to do with the code — which parts, and whether it is
   modification, testing, building, or redistribution.
3. The version of Atlas you are working from (see `CHANGELOG.md`).

Permission is granted per request in writing by the author. Until you hold
that written permission, do not open pull requests or publish modified copies
of this repository.

## Reporting problems

Bug reports are welcome through the repository's issue tracker using the bug
report template under `.github/ISSUE_TEMPLATE/`. Security issues must follow
`SECURITY.md` instead and be reported privately.

## How the author runs checks locally

This section documents the local validation loop for reference only; running
these commands against the code also falls under the licensing stance above.

```powershell
# One-shot full loop (migrations, pytest, mypy, ruff, service smoke check)
.\scripts\validate.ps1

# Python gates (inside .venv)
.venv\Scripts\python -m pytest
.venv\Scripts\python -m mypy apps\api packages\my-engine packages\my-dl tests
.venv\Scripts\python -m ruff check .

# Frontend gates (inside apps\web)
npm run check   # tsc --noEmit
npm run lint
npm test        # vitest component tests
```

The same gates run on every push and pull request via
`.github/workflows/ci.yml`, which does not depend on the local `.venv`.
