"""MY-DL: minimal but real HTTP downloader satisfying the Atlas CLI contract.

Command contract:

    my_dl.cli download <url> --output <path> [--format <code>]

Progress lines written to stdout (one JSON object per line):

    {"type": "progress", "percent": 45.2, "speed": 102400, "eta": 10.5, "filename": "file.zip"}

Exit codes:
    0  success
    1  error
    2  cancelled

Pause/resume: on SIGTERM the download saves state and exits with code 2 so
the caller can resume from the saved byte offset on the next invocation.
On SIGCONT (Unix) the download continues. On Windows SIGTERM is treated as
cancel because SIGCONT is not supported; callers must restart the process.

The script uses chunked streaming via requests so progress is reported
while bytes arrive.
"""

from __future__ import annotations

import json
import signal
import sys
import time
from argparse import ArgumentParser, Namespace
from pathlib import Path

try:
    import requests
except ImportError:
    print(json.dumps({"type": "error", "message": "requests is not installed"}), flush=True)
    sys.exit(1)

CHUNK_BYTES = 65_536
PROGRESS_INTERVAL_SECONDS = 0.25
PARTIAL_SUFFIX = ".part"

_paused = False
_cancelled = False


def _handle_sigterm(signum: int, frame: object) -> None:
    """Mark the download as cancelled on SIGTERM."""
    global _cancelled
    _cancelled = True


def _handle_sigcont(signum: int, frame: object) -> None:
    """Mark the download as resumed on SIGCONT (Unix only)."""
    global _paused
    _paused = False


def _emit(data: dict[str, object]) -> None:
    print(json.dumps(data), flush=True)


def _resume_offset(partial: Path) -> int:
    """Return the byte offset to resume from if a partial file exists."""
    if partial.is_file():
        return partial.stat().st_size
    return 0


def download(url: str, destination: Path, format_option: str | None) -> int:
    """Download url to destination. Returns an exit code (0/1/2)."""
    signal.signal(signal.SIGTERM, _handle_sigterm)
    if hasattr(signal, "SIGCONT"):
        signal.signal(signal.SIGCONT, _handle_sigcont)  # type: ignore[attr-defined]

    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + PARTIAL_SUFFIX)
    resume_at = _resume_offset(partial)
    filename = destination.name

    restarted = False
    response = None
    while True:
        headers: dict[str, str] = {}
        if resume_at > 0:
            headers["Range"] = f"bytes={resume_at}-"
        try:
            response = requests.get(
                url,
                headers=headers,
                stream=True,
                timeout=60,
            )
        except requests.RequestException as exc:
            _emit({"type": "error", "message": str(exc)})
            return 1

        # A server that ignores Range answers 200 with the full body; appending
        # that to a stale partial would corrupt the file, so restart cleanly.
        if resume_at > 0 and response.status_code == 200 and not restarted:
            restarted = True
            resume_at = 0
            try:
                partial.unlink()
            except OSError:
                pass
            continue
        break

    assert response is not None
    if response.status_code not in (200, 206):
        _emit({"type": "error", "message": f"HTTP {response.status_code}"})
        return 1

    content_length = response.headers.get("content-length")
    total: int | None = None
    if content_length is not None and content_length.isdigit():
        total = int(content_length) + resume_at

    received = resume_at
    last_emit = time.monotonic()
    speed_window: list[tuple[float, int]] = []

    mode = "ab" if resume_at > 0 else "wb"
    try:
        with partial.open(mode) as fh:
            for chunk in response.iter_content(chunk_size=CHUNK_BYTES):
                if _cancelled:
                    _emit({"type": "cancelled", "filename": filename})
                    return 2
                if _paused:
                    time.sleep(0.1)
                    continue
                fh.write(chunk)
                now = time.monotonic()
                received += len(chunk)
                speed_window.append((now, len(chunk)))
                speed_window = [(t, b) for t, b in speed_window if now - t <= 2.0]
                elapsed_window = now - speed_window[0][0] if len(speed_window) > 1 else 0.001
                total_window_bytes = sum(b for _, b in speed_window)
                speed = total_window_bytes / elapsed_window if elapsed_window > 0 else 0.0
                if now - last_emit >= PROGRESS_INTERVAL_SECONDS:
                    percent = (received / total * 100.0) if total else 0.0
                    eta = ((total - received) / speed) if (speed > 0 and total) else None
                    _emit({
                        "type": "progress",
                        "percent": round(percent, 1),
                        "speed": int(speed),
                        "eta": round(eta, 1) if eta is not None else None,
                        "filename": filename,
                        "received_bytes": received,
                        "total_bytes": total,
                    })
                    last_emit = now
    except OSError as exc:
        _emit({"type": "error", "message": f"write error: {exc}"})
        return 1

    if _cancelled:
        _emit({"type": "cancelled", "filename": filename})
        return 2

    partial.replace(destination)
    if total is not None and received != total:
        destination.unlink(missing_ok=True)
        _emit({
            "type": "error",
            "message": f"size mismatch: expected {total} bytes, wrote {received}",
        })
        return 1
    _emit({
        "type": "complete",
        "percent": 100.0,
        "speed": 0,
        "eta": 0,
        "filename": filename,
        "received_bytes": received,
        "total_bytes": total if total is not None else received,
    })
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point for the my-dl CLI."""
    parser = ArgumentParser(
        prog="my-dl",
        description="MY-DL: Atlas embedded HTTP downloader",
    )
    parser.add_argument("--version", action="store_true", help="Print the version")
    sub = parser.add_subparsers(dest="command")

    dl = sub.add_parser("download", help="Download a URL to a local file")
    dl.add_argument("url", help="URL to download")
    dl.add_argument("--output", required=True, help="Destination file path")
    dl.add_argument("--format", dest="format_option", default=None, help="Format code hint")

    args: Namespace = parser.parse_args(argv)

    if args.version:
        print("my-dl 1.0.0")
        return 0

    if args.command != "download":
        parser.print_help()
        return 1

    return download(
        url=args.url,
        destination=Path(args.output),
        format_option=getattr(args, "format_option", None),
    )


if __name__ == "__main__":
    sys.exit(main())
