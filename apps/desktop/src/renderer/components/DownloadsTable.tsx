import type { ReactElement } from "react";

import type { DownloadRecord, DownloadStatus } from "@atlas/shared";

import { formatProgress, progressPercent } from "../lib/format";

interface DownloadsTableProps {
  records: DownloadRecord[];
  onPause: (downloadId: string) => void;
  onResume: (downloadId: string) => void;
  onRetry: (downloadId: string) => void;
}

const STATUS_CLASS: Record<DownloadStatus, string> = {
  pending: "bg-slate-800 text-slate-300",
  downloading: "bg-sky-900/70 text-sky-200",
  paused: "bg-amber-900/70 text-amber-200",
  completed: "bg-emerald-900/70 text-emerald-200",
  failed: "bg-rose-900/70 text-rose-200",
};

const PAUSABLE: ReadonlySet<DownloadStatus> = new Set(["pending", "downloading"]);

export function DownloadsTable({
  records,
  onPause,
  onResume,
  onRetry,
}: DownloadsTableProps): ReactElement {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-800">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-900/80 text-xs uppercase tracking-wide text-slate-400">
          <tr>
            <th className="px-4 py-3">File</th>
            <th className="px-4 py-3">Status</th>
            <th className="px-4 py-3">Progress</th>
            <th className="px-4 py-3">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800 bg-slate-900/40">
          {records.length === 0 ? (
            <tr>
              <td className="px-4 py-6 text-slate-400" colSpan={4}>
                no downloads yet
              </td>
            </tr>
          ) : (
            records.map((record) => (
              <tr key={record.download_id}>
                <td className="px-4 py-3">
                  <p className="font-medium text-slate-100">{record.filename}</p>
                  <p className="max-w-md truncate text-xs text-slate-500" title={record.url}>
                    {record.url}
                  </p>
                  {record.error !== null ? (
                    <p className="text-xs text-rose-300">{record.error}</p>
                  ) : null}
                </td>
                <td className="px-4 py-3">
                  <span className={`rounded px-2 py-0.5 text-xs ${STATUS_CLASS[record.status]}`}>
                    {record.status}
                  </span>
                  <p className="mt-1 text-xs text-slate-500">
                    {record.engine_name ?? "engine pending"}
                  </p>
                </td>
                <td className="w-56 px-4 py-3">
                  <div className="h-1.5 w-full rounded bg-slate-800">
                    <div
                      className="h-1.5 rounded bg-sky-500"
                      style={{ width: `${progressPercent(record.received_bytes, record.total_bytes)}%` }}
                    />
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {formatProgress(record.received_bytes, record.total_bytes)}
                  </p>
                </td>
                <td className="px-4 py-3">
                  <div className="flex gap-2">
                    <button
                      className="rounded border border-slate-700 px-2 py-1 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                      disabled={!PAUSABLE.has(record.status)}
                      onClick={() => onPause(record.download_id)}
                      type="button"
                    >
                      Pause
                    </button>
                    <button
                      className="rounded border border-slate-700 px-2 py-1 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                      disabled={record.status !== "paused"}
                      onClick={() => onResume(record.download_id)}
                      type="button"
                    >
                      Resume
                    </button>
                    <button
                      className="rounded border border-slate-700 px-2 py-1 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                      disabled={record.status !== "failed"}
                      onClick={() => onRetry(record.download_id)}
                      type="button"
                    >
                      Retry
                    </button>
                  </div>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
