import type { ReactElement } from "react";
import { NavLink, Outlet } from "react-router-dom";

const LINK_CLASS = ({ isActive }: { isActive: boolean }) =>
  [
    "rounded px-3 py-1.5 text-sm font-medium",
    isActive ? "bg-slate-800 text-slate-50" : "text-slate-400 hover:text-slate-200",
  ].join(" ");

export function Layout(): ReactElement {
  return (
    <div className="min-h-screen bg-slate-950">
      <header className="border-b border-slate-800 bg-slate-900/60">
        <div className="mx-auto flex max-w-5xl items-center gap-6 px-6 py-4">
          <span className="text-lg font-semibold tracking-tight text-slate-50">Atlas</span>
          <nav className="flex gap-2">
            <NavLink className={LINK_CLASS} to="/">
              Status
            </NavLink>
            <NavLink className={LINK_CLASS} to="/downloads">
              Downloads
            </NavLink>
            <NavLink className={LINK_CLASS} to="/settings">
              Settings
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
