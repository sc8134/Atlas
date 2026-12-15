import { useEffect, useState, type FormEvent, type ReactElement } from "react";

import type { SettingsPayload, SettingsUpdatePayload } from "@atlas/shared";

import {
  settingsIssues,
  settingsUpdateFromValues,
  type SettingsFormValues,
} from "../lib/validation";

interface SettingsFormProps {
  settings: SettingsPayload;
  saving: boolean;
  onSubmit: (payload: SettingsUpdatePayload) => void;
}

const inputClass =
  "mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500";

export function SettingsForm({ settings, saving, onSubmit }: SettingsFormProps): ReactElement {
  const [values, setValues] = useState<SettingsFormValues>(formValuesFrom(settings));
  useEffect(() => {
    setValues(formValuesFrom(settings));
  }, [settings]);

  const issues = settingsIssues(values, settings.engine_choices);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (Object.keys(issues).length > 0) {
      return;
    }
    onSubmit(settingsUpdateFromValues(values));
  }

  return (
    <form className="max-w-xl space-y-5" onSubmit={handleSubmit}>
      <label className="block text-sm">
        <span className="text-slate-300">Download directory</span>
        <input
          className={inputClass}
          onChange={(event) => setValues({ ...values, downloadDirectory: event.target.value })}
          type="text"
          value={values.downloadDirectory}
        />
        {issues.downloadDirectory !== undefined ? (
          <span className="text-xs text-rose-300">{issues.downloadDirectory}</span>
        ) : null}
      </label>
      <label className="block text-sm">
        <span className="text-slate-300">Parallel downloads</span>
        <input
          className={inputClass}
          onChange={(event) => setValues({ ...values, maxConcurrent: event.target.value })}
          type="number"
          value={values.maxConcurrent}
        />
        {issues.maxConcurrent !== undefined ? (
          <span className="text-xs text-rose-300">{issues.maxConcurrent}</span>
        ) : null}
      </label>
      <label className="block text-sm">
        <span className="text-slate-300">Preferred engine</span>
        <select
          className={inputClass}
          onChange={(event) => setValues({ ...values, preferredEngine: event.target.value })}
          value={values.preferredEngine}
        >
          <option value="auto">auto</option>
          {settings.engine_choices.map((engine) => (
            <option key={engine} value={engine}>
              {engine}
            </option>
          ))}
        </select>
      </label>
      <label className="block text-sm">
        <span className="text-slate-300">MY-DL executable path</span>
        <input
          className={inputClass}
          onChange={(event) => setValues({ ...values, myDlExecutable: event.target.value })}
          placeholder="leave empty when MY-DL is not installed"
          type="text"
          value={values.myDlExecutable}
        />
      </label>
      <button
        className="rounded bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
        disabled={saving || Object.keys(issues).length > 0}
        type="submit"
      >
        {saving ? "Saving" : "Save settings"}
      </button>
    </form>
  );
}

function formValuesFrom(settings: SettingsPayload): SettingsFormValues {
  return {
    downloadDirectory: settings.download_directory,
    maxConcurrent: String(settings.max_concurrent_downloads),
    preferredEngine: settings.preferred_engine,
    myDlExecutable: settings.my_dl_executable ?? "",
  };
}
