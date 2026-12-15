import type { ReactElement } from "react";

import { SettingsForm } from "../components/SettingsForm";
import { useSettings, useUpdateSettings } from "../hooks/useService";

export function SettingsPage(): ReactElement {
  const settings = useSettings();
  const update = useUpdateSettings();

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-50">Settings</h1>
        <p className="text-sm text-slate-400">
          Stored in the Atlas service database and applied to new transfers immediately.
        </p>
      </header>
      {settings.data === undefined ? (
        <p className="text-sm text-slate-400">
          {settings.isError ? "settings could not be loaded from the service" : "loading settings"}
        </p>
      ) : (
        <>
          <SettingsForm
            onSubmit={(payload) => update.mutate(payload)}
            settings={settings.data}
            saving={update.isPending}
          />
          <p className="text-xs text-slate-500">
            {update.isError
              ? `save failed: ${update.error instanceof Error ? update.error.message : "unknown error"}`
              : update.isSuccess
                ? "settings saved"
                : "changes apply to every new download"}
          </p>
        </>
      )}
    </section>
  );
}
