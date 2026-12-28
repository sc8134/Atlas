# ADR 002 – Local LLM via llama-cpp-python + GGUF (Phi-4 Mini)

**Status:** Accepted  
**Date:** 2024-12  
**Deciders:** Atlas core team

---

## Context

Atlas needs an AI assistant that can answer questions about downloads, help plan searches, and explain errors—without requiring the user to sign up for an account, obtain an API key, or have an internet connection while using those features.

The user base is non-technical desktop users on Windows. The feasibility constraints are:

- **No mandatory internet dependency at runtime**: a user may be downloading content specifically because they are offline and want it available locally.
- **No separate install requirement**: every dependency must be bundled in the Atlas installer. Telling a user to "install Ollama first" creates a barrier that many will not clear.
- **Reasonable hardware requirements**: the target machine is a modern Windows laptop with 8 GB RAM. The model must fit comfortably in ~2.5 GB of RAM.
- **Python-native**: the Atlas service is Python. A native C++ binding accessed from Python avoids a subprocess boundary and simplifies error propagation.

## Decision

We use **llama-cpp-python** (a Python binding for llama.cpp) to run **Phi-4 Mini** in GGUF format.

- `LocalLLMProvider` (in `atlas_ai/llm/provider.py`) downloads the model from Hugging Face and stores it in `%LOCALAPPDATA%\AtlasAI\models\`. The download is lazy: app startup only loads an already-present model file, and the download itself starts the first time the user opens the AI Agent drawer (`POST /api/v1/ai/model-start`) or chats with the agent.
- The model file is approximately 2.3 GB (Q4_K_S quantisation). RAM usage during inference is roughly equal to the model file size.
- Inference runs on CPU by default; GPU offloading is available via llama.cpp's `n_gpu_layers` parameter if the user has a compatible GPU.
- `AIPipeline.build()` (in `atlas_ai/pipeline.py`) accepts a `llm_provider` argument. When `enable_llm=False` in `ServiceSettings`, `container.py` passes `None` for the provider. `AIPipeline` degrades gracefully: chat still responds to intent-classified commands, it just cannot generate freeform answers.

## Rationale

**Why llama-cpp-python over Ollama:**  
Ollama requires the user to install a separate background service on their machine. That is an additional system-level dependency that the Atlas installer cannot bundle and cannot guarantee will be present. llama-cpp-python compiles into a wheel; it ships with the Atlas virtualenv.

**Why llama-cpp-python over a cloud API (Groq, OpenAI, etc.):**  
Cloud APIs require an internet connection and an API key. Both create friction. API keys cannot be bundled securely. The optional `ATLAS_GROQ_API_KEY` environment variable is offered as a supplement, but the base product must work without it.

**Why Phi-4 Mini:**  
At roughly 2.3 GB quantised, Phi-4 Mini fits on 8 GB laptops with memory to spare for the OS and Atlas itself. It answers factual questions, explains errors, and performs basic reasoning well enough for the in-app assistant's scope. Larger models (Mistral 7B, Llama 3 8B) would exceed RAM budgets on typical consumer hardware.

## Consequences

**Positive:**

- Fully offline, fully local—no data leaves the machine.
- No API key onboarding friction.
- Model is bundled/downloaded once and reused across sessions.
- `LocalLLMProvider` can fall back to Groq if `ATLAS_GROQ_API_KEY` is set, giving power users a faster option.

**Negative:**

- The model download is deferred until the user first opens the AI Agent drawer. Progress is shown via `ensure_ready()` / `download_progress`.
- CPU inference is slow (~1–3 tokens/second on a modern laptop CPU without GPU offloading).
- Model quality is below GPT-4 class; complex reasoning tasks may produce errors.

## Upgrade Path

To swap the model or the inference backend:

1. Write a new class that implements the same interface as `LocalLLMProvider` (specifically: `ensure_ready()`, `generate(prompt)` / `chat(messages)`, and `status` property).
2. Register the new provider in `container.py` where `LocalLLMProvider` is currently instantiated.
3. `AIPipeline` calls the provider through the interface only; no changes are needed in `pipeline.py` or in any agent.

This means moving to a larger model (Mistral 7B, Phi-4 full), adding GPU offloading configuration, or replacing llama.cpp with ExLlamaV2 requires touching exactly one file.

## Opt-in BitTorrent seeding of the model
First-launch users download roughly 2.3 GB from Hugging Face. To let installs share that bandwidth, Atlas can also seed the finished GGUF file over BitTorrent. The behaviour is strictly opt-in via the Settings toggle `Help other Atlas users download faster (seed AI model via BitTorrent)` (`AppSettings.enable_bt_seeding`, default `False`; deployments can force the gate with `ATLAS_ENABLE_BT_SEEDING`).

How it works:
- Hugging Face publishes no public torrent for the GGUF file, so Atlas builds a minimal trackerless `.torrent` itself: `Aria2cDownloadManager` hashes the file into SHA-1 pieces (256 KiB pieces), bencodes the single-file `info` dictionary, and writes `<model>.torrent` plus its info hash and recorded file length next to the model.
- Seeding runs aria2c as a detached background process with `--bt-seed-unverified=true --enable-dht=true --seed-ratio=0.0`, so the completed file is shared without re-hashing 2.3 GB and without blocking the app. `--seed-ratio=0.0` is a deliberate policy decision: the seeder keeps uploading while the toggle is on instead of exiting after aria2c's default one uploaded copy. Full tracker-based seeding would additionally require announcing to a public tracker; Atlas deliberately seeds DHT-only and never contacts a third-party tracker.
- Seeding starts after a successful model download, at service start when the model is already on disk, or immediately when the Settings toggle is turned on. If aria2c is missing or seeding fails for any reason, Atlas logs a warning and continues; downloads and chat are unaffected.
- A stored `.torrent` is reused only while its recorded file length matches the model on disk; a torrent hashed from an interrupted partial download is rebuilt before seeding. While an aria2 `.aria2` control file exists (download still partial), seeding is skipped entirely.
- Turning the toggle off stops the running aria2c seeder (`AIPipeline.stop_bt_seeding` -> provider/manager `stop_seeding`, terminate then kill), so the opt-out takes effect immediately instead of at service exit. The aria2c process is also terminated when the service exits, so no seeder outlives Atlas.
- The swarm is DHT-only and has no tracker, so a downloader needs the info hash: `GET /api/v1/settings/features` returns `bt_seed_magnet` (also present on `/ai/llm/status`, `/ai/tiny/status` and `/ai/model/status` as `bt_seed_magnet`), and the Settings page shows the magnet link next to the toggle so the user can hand it to another Atlas install. Downloads still come from Hugging Face over HTTP; manual magnet sharing is the discovery path, which keeps Atlas from trusting an unverified peer for model bytes.
