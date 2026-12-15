import type { ReactElement } from "react";
import { Route, Routes } from "react-router-dom";

import { Layout } from "./components/Layout";
import { DownloadsPage } from "./pages/DownloadsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StatusPage } from "./pages/StatusPage";

export function App(): ReactElement {
  return (
    <Routes>
      <Route element={<Layout />} path="/">
        <Route element={<StatusPage />} index />
        <Route element={<SettingsPage />} path="settings" />
        <Route element={<DownloadsPage />} path="downloads" />
      </Route>
    </Routes>
  );
}
