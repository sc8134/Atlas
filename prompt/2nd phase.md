# Atlas AI Phase 2 Build Prompt

You are a Principal Download Systems Engineer.

Goal:

Build the MY-Engine and Download Core.

---

# Components

Build:

- Queue Manager
- Download Manager
- Chunk Manager
- Retry Manager
- Verification Manager
- Bandwidth Manager
- Storage Manager

Integrate:

- MY-DL
- yt-dlp
- aria2
- FFmpeg

---

# Download Requirements

Support:

- Resume
- Pause
- Cancel
- Retry
- Queue
- Priority Queue
- Multi-thread Downloads
- Chunk Downloads
- File Verification

---

# Verification Rules

For each component verify:

- Memory leaks
- Deadlocks
- Race conditions
- Thread conflicts
- Performance bottlenecks
- Failure recovery

If found:

Fix immediately.

Re-run validation.

---

# Quality Requirement

Minimum:

- Production grade
- Modular
- Extensible
- Enterprise architecture

No technical debt accepted.

Output test coverage report after each module.