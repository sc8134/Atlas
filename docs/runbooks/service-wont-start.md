# Runbook: Atlas Service Won't Start

This checklist covers the most common reasons the Atlas background service fails to start and how to fix each one.

---

## 1. Port Already in Use

**Symptom:** The service exits immediately with `[Errno 10048] error while attempting to bind on address` or similar.

**Diagnosis:**

```powershell
# Find what is listening on the Atlas port (default 7474, or check service.json)
netstat -ano | findstr :7474
# Note the PID in the last column
Get-Process -Id <PID>
```

**Fix:**

```powershell
# Kill the conflicting process (replace <PID>)
Stop-Process -Id <PID> -Force
```

If another Atlas instance is already running, check the system tray first. Right-click the Atlas tray icon and choose **Quit** before restarting.

---

## 2. Database Migration Failure

**Symptom:** Log line `alembic.util.exc.CommandError` or `sqlalchemy.exc.OperationalError` shortly after startup.

**Find the log:**

```powershell
# Default log location
notepad "$env:LOCALAPPDATA\AtlasAI\logs\atlas-service.log"
```

**Diagnosis:** Look for `alembic` or `migration` near the error. Common causes:

- `atlas.db` is locked by another process (another Atlas instance).
- A migration script references a column that was manually deleted.

**Fix:**

```powershell
# 1. Make sure no Atlas process is running
Get-Process atlas* | Stop-Process -Force

# 2. Run migrations manually from the project root
.venv\Scripts\python -m alembic -c database\alembic.ini upgrade head
```

If migrations still fail, see section 5 (corrupted atlas.db).

---

## 3. Missing LOCALAPPDATA Environment Variable

**Symptom:** `KeyError: 'LOCALAPPDATA'` or the data directory cannot be created.

**Diagnosis:**

```powershell
echo $env:LOCALAPPDATA
# Should print something like C:\Users\YourName\AppData\Local
```

**Fix:** This variable is always set by Windows for interactive sessions. It may be missing in a service account or a minimal container. Set it explicitly:

```powershell
$env:LOCALAPPDATA = "$env:USERPROFILE\AppData\Local"
```

Or set `ATLAS_DATA_DIRECTORY` to an explicit path that the service account can write to:

```powershell
$env:ATLAS_DATA_DIRECTORY = "C:\ProgramData\AtlasAI"
```

---

## 4. Corrupted atlas.db

**Symptom:** `sqlite3.DatabaseError: database disk image is malformed` in the log.

**Fix:**

```powershell
# 1. Stop all Atlas processes
Get-Process atlas* | Stop-Process -Force

# 2. Back up the corrupted file
Copy-Item "$env:LOCALAPPDATA\AtlasAI\atlas.db" "$env:LOCALAPPDATA\AtlasAI\atlas.db.bak"

# 3. Delete it — Atlas will create a fresh database on next start
Remove-Item "$env:LOCALAPPDATA\AtlasAI\atlas.db"

# 4. Start Atlas again
```

**Note:** Deleting `atlas.db` loses all download history, settings, and media library records. Settings are re-applied from defaults on next start. Downloads already on disk are unaffected.

---

## 5. Python Path / Import Errors

**Symptom:** `ModuleNotFoundError` for any `atlas_*` package, or `ImportError` for a third-party library.

**Diagnosis:**

```powershell
# Check whether the venv is active and contains the packages
.venv\Scripts\python -c "import atlas_service; print('OK')"
.venv\Scripts\python -c "import fastapi; print('OK')"
```

**Fix:**

```powershell
# Re-install all dependencies
.venv\Scripts\pip install -e ".[dev]" --quiet

# Or, if using the requirements files:
.venv\Scripts\pip install -r requirements.txt --quiet
```

If the venv itself is corrupted:

```powershell
Remove-Item -Recurse -Force .venv
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
```

---

## 6. Checking the Log File

The service writes all output to a rotating log file. Check this first for any error:

```powershell
# Default location
Get-Content "$env:LOCALAPPDATA\AtlasAI\logs\atlas-service.log" -Tail 100

# If ATLAS_DATA_DIRECTORY was overridden:
Get-Content "$env:ATLAS_DATA_DIRECTORY\logs\atlas-service.log" -Tail 100
```

The log rotates at midnight UTC and keeps 5 days of history (files named `atlas-service.log.YYYY-MM-DD`).

To enable verbose debug logging, set `ATLAS_LOG_LEVEL=DEBUG` before starting the service.  
To enable JSON-structured log output, set `ATLAS_LOG_JSON=1`.
