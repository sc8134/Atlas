import { useState, type FormEvent, type ReactElement } from "react";

import { downloadUrlIssue } from "../lib/validation";

interface NewDownloadFormProps {
  creating: boolean;
  onCreate: (url: string) => void;
}

export function NewDownloadForm({ creating, onCreate }: NewDownloadFormProps): ReactElement {
  const [url, setUrl] = useState("");
  const issue = downloadUrlIssue(url);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (issue !== null) {
      return;
    }
    onCreate(url.trim());
    setUrl("");
  }

  return (
    <form className="flex flex-col gap-2 sm:flex-row" onSubmit={handleSubmit}>
      <input
        className="flex-1 rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
        onChange={(event) => setUrl(event.target.value)}
        placeholder="https://example.com/file.iso"
        type="text"
        value={url}
      />
      <button
        className="rounded bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
        disabled={creating || issue !== null}
        type="submit"
      >
        {creating ? "Adding" : "Add download"}
      </button>
      {url.length > 0 && issue !== null ? (
        <span className="text-xs text-rose-300 sm:self-center">{issue}</span>
      ) : null}
    </form>
  );
}
