/** TanStack Query hooks wrapping the preload bridge. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { SettingsUpdatePayload } from "@atlas/shared";

import { getBridge } from "../api/bridge";

const HEALTH_REFETCH_MS = 2000;
const DOWNLOADS_REFETCH_MS = 1000;

export function useServiceHealth() {
  const bridge = getBridge();
  return useQuery({
    queryKey: ["service", "health"],
    queryFn: () => bridge.getHealth(),
    refetchInterval: HEALTH_REFETCH_MS,
    retry: false,
  });
}

export function useConnectionState() {
  const bridge = getBridge();
  return useQuery({
    queryKey: ["service", "connection"],
    queryFn: () => bridge.getConnectionState(),
    refetchInterval: HEALTH_REFETCH_MS,
    retry: false,
  });
}

export function useSettings() {
  const bridge = getBridge();
  return useQuery({
    queryKey: ["settings"],
    queryFn: () => bridge.getSettings(),
    retry: false,
  });
}

export function useUpdateSettings() {
  const bridge = getBridge();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: SettingsUpdatePayload) => bridge.updateSettings(payload),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["settings"] });
    },
  });
}

export function useEngines() {
  const bridge = getBridge();
  return useQuery({
    queryKey: ["engines"],
    queryFn: () => bridge.listEngines(),
    retry: false,
  });
}

export function useDownloads() {
  const bridge = getBridge();
  return useQuery({
    queryKey: ["downloads"],
    queryFn: () => bridge.listDownloads(),
    refetchInterval: DOWNLOADS_REFETCH_MS,
    retry: false,
  });
}

function useDownloadMutation(action: "pause" | "resume" | "retry" | "create") {
  const bridge = getBridge();
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: (downloadId: string) => {
      if (action === "pause") {
        return bridge.pauseDownload(downloadId);
      }
      if (action === "resume") {
        return bridge.resumeDownload(downloadId);
      }
      if (action === "retry") {
        return bridge.retryDownload(downloadId);
      }
      return bridge.createDownload(downloadId);
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["downloads"] });
    },
  });
  return mutation;
}

export function usePauseDownload() {
  return useDownloadMutation("pause");
}

export function useResumeDownload() {
  return useDownloadMutation("resume");
}

export function useRetryDownload() {
  return useDownloadMutation("retry");
}

export function useCreateDownload() {
  return useDownloadMutation("create");
}
