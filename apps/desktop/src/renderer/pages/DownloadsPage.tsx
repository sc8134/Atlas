import type { ReactElement } from "react";

import { DownloadsTable } from "../components/DownloadsTable";
import { NewDownloadForm } from "../components/NewDownloadForm";
import {
  useCreateDownload,
  useDownloads,
  usePauseDownload,
  useResumeDownload,
  useRetryDownload,
} from "../hooks/useService";

export function DownloadsPage(): ReactElement {
  const downloads = useDownloads();
  const create = useCreateDownload();
  const pause = usePauseDownload();
  const resume = useResumeDownload();
  const retry = useRetryDownload();

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-50">Downloads</h1>
        <p className="text-sm text-slate-400">
          Transfers keep running in the background service even when this window closes.
        </p>
      </header>
      <NewDownloadForm creating={create.isPending} onCreate={(url) => create.mutate(url)} />
      {create.isError ? (
        <p className="text-xs text-rose-300">
          could not add the download:{" "}
          {create.error instanceof Error ? create.error.message : "unknown error"}
        </p>
      ) : null}
      <DownloadsTable
        onPause={(downloadId) => pause.mutate(downloadId)}
        onRetry={(downloadId) => retry.mutate(downloadId)}
        onResume={(downloadId) => resume.mutate(downloadId)}
        records={downloads.data ?? []}
      />
      {downloads.isError ? (
        <p className="text-xs text-rose-300">the download list could not be refreshed</p>
      ) : null}
    </section>
  );
}
