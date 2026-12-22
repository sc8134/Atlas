# Runbook: Conversion Job Stuck

A conversion job is "stuck" when it stays in `running` status indefinitely and no progress is visible in the UI. This runbook explains how to diagnose and recover.

---

## 1. Identify Stuck Jobs

**Via the API:**

```powershell
# Replace <token> with the service token from %LOCALAPPDATA%\AtlasAI\service.json
$headers = @{ Authorization = "Bearer <token>" }
Invoke-RestMethod -Uri "http://localhost:7474/api/v1/media/convert?status=running" -Headers $headers
```

**Via SQLite directly:**

```powershell
# Open the database
& "$env:LOCALAPPDATA\AtlasAI\atlas.db" # (use DB Browser for SQLite or sqlite3.exe)
```

```sql
SELECT id, media_item_id, target_format, status, created_at, error
FROM conversion_jobs
WHERE status = 'running';
```

A job created more than 15 minutes ago and still `running` is likely stuck.

---

## 2. Check the FFmpeg Process

If the job is stuck, FFmpeg may be hanging:

1. Open **Task Manager** (Ctrl+Shift+Esc).
2. Go to the **Details** tab.
3. Look for `ffmpeg.exe`. If it shows 0% CPU for more than a few minutes while a job is "running", it is likely hung.
4. Right-click `ffmpeg.exe` → **End task**.

The Atlas service will detect the process exit, mark the job as `failed` with the error message, and free the queue for the next job.

---

## 3. Cancel a Stuck Job via the API

**Cancel one job:**

```powershell
$jobId = "<job-id-from-step-1>"
$headers = @{ Authorization = "Bearer <token>" }
Invoke-RestMethod -Uri "http://localhost:7474/api/v1/media/convert/$jobId" `
  -Method DELETE -Headers $headers
```

If DELETE is not supported by your version, use PATCH:

```powershell
$body = '{"status": "cancelled"}'
Invoke-RestMethod -Uri "http://localhost:7474/api/v1/media/convert/$jobId" `
  -Method PATCH -Headers $headers -Body $body -ContentType "application/json"
```

---

## 4. Service Restart Procedure

If the job cannot be cancelled via the API, restart the service. On restart:

1. `ConversionQueue.start()` scans for jobs with `status = 'running'`.
2. Each is marked `failed` with `error = "interrupted by restart"`.
3. The queue starts fresh.

**To restart:**

```powershell
# 1. Find the Atlas service process
Get-Process atlas-service -ErrorAction SilentlyContinue

# 2. Send a graceful shutdown request via the API
$headers = @{ Authorization = "Bearer <token>" }
Invoke-RestMethod -Uri "http://localhost:7474/api/v1/service/shutdown" `
  -Method POST -Headers $headers

# 3. Wait 5 seconds, then verify it has exited
Start-Sleep 5
Get-Process atlas-service -ErrorAction SilentlyContinue

# 4. If still running, force-kill it
Get-Process atlas-service | Stop-Process -Force

# 5. Start Atlas again (via the launcher or the tray icon)
```

---

## 5. Mark Jobs Failed Directly in SQLite

If the service cannot start after a stuck job, fix the database directly:

```sql
UPDATE conversion_jobs
SET status = 'failed', error = 'manually reset'
WHERE status = 'running';
```

Then restart Atlas.

---

## 6. Retry After Fixing

Once the queue is clear, re-submit the conversion from the Media Library page:

1. Navigate to **Media Library**.
2. Find the item you wanted to convert.
3. Click **Convert** and choose the target format again.

---

## 7. Prevent Recurrence

- Ensure the target drive has adequate free space (conversion needs ~2× the source file size).
- If FFmpeg hangs consistently on a specific file, the file may be corrupted. Try re-downloading it.
- Check `atlas-service.log` for `ffmpeg exited` lines to see the exact FFmpeg error code.
