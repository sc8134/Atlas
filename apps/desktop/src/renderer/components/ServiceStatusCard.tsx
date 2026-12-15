import type { ReactElement } from "react";

import type { EngineStatus, ServiceConnectionState, ServiceHealth } from "@atlas/shared";

interface ServiceStatusCardProps {
  connection: ServiceConnectionState | null;
  health: ServiceHealth | null;
  engines: EngineStatus[];
}

export function ServiceStatusCard({
  connection,
  health,
  engines,
}: ServiceStatusCardProps): ReactElement {
  return (
    <section className="grid gap-4 md:grid-cols-3">
      <article className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <h2 className="text-sm font-semibold text-slate-300">Service</h2>
        <p className="mt-2 text-2xl font-semibold text-slate-50">
          {connection?.running ? "Running" : connection === null ? "Checking" : "Not reachable"}
        </p>
        <p className="mt-1 text-xs text-slate-400">
          {connection?.port !== null && connection?.port !== undefined
            ? `loopback port ${connection.port}`
            : "no service descriptor yet"}
        </p>
        <p className="mt-2 text-xs text-slate-400">{connection?.detail ?? ""}</p>
      </article>
      <article className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <h2 className="text-sm font-semibold text-slate-300">Version</h2>
        <p className="mt-2 text-2xl font-semibold text-slate-50">{health?.version ?? "unknown"}</p>
        <p className="mt-1 text-xs text-slate-400">
          {health ? `up for ${Math.round(health.uptime_seconds)} seconds` : "waiting for health data"}
        </p>
      </article>
      <article className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
        <h2 className="text-sm font-semibold text-slate-300">Engines</h2>
        <ul className="mt-2 space-y-1">
          {engines.length === 0 ? (
            <li className="text-xs text-slate-400">no engine report yet</li>
          ) : (
            engines.map((engine) => (
              <li className="flex items-center justify-between text-sm" key={engine.name}>
                <span className="text-slate-200">{engine.name}</span>
                <span
                  className={
                    engine.available
                      ? "rounded bg-emerald-900/60 px-2 py-0.5 text-xs text-emerald-200"
                      : "rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-400"
                  }
                >
                  {engine.available ? "available" : "not installed"}
                </span>
              </li>
            ))
          )}
        </ul>
      </article>
    </section>
  );
}
