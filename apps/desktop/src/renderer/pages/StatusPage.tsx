import type { ReactElement } from "react";

import { ServiceStatusCard } from "../components/ServiceStatusCard";
import {
  useConnectionState,
  useEngines,
  useServiceHealth,
} from "../hooks/useService";

export function StatusPage(): ReactElement {
  const connection = useConnectionState();
  const health = useServiceHealth();
  const engines = useEngines();

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-50">Foundation status</h1>
        <p className="text-sm text-slate-400">
          Atlas talks to its background service on the loopback interface with a per-run token.
        </p>
      </header>
      <ServiceStatusCard
        connection={connection.data ?? null}
        engines={engines.data ?? []}
        health={health.data ?? null}
      />
      <p className="text-xs text-slate-500">
        {health.isError
          ? "health polling failed, the service may be restarting"
          : "health polling refreshes every two seconds"}
      </p>
    </section>
  );
}
