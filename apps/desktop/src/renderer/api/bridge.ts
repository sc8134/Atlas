import type { AtlasBridge } from "@atlas/shared";

/** Access to the preload bridge, guarded so failures read clearly in the UI. */
export function getBridge(): AtlasBridge {
  if (typeof window === "undefined") {
    throw new Error("the Atlas bridge is only available inside the desktop renderer");
  }
  const bridge = window.atlas;
  if (bridge === undefined) {
    throw new Error("the Atlas bridge is missing from this window");
  }
  return bridge;
}
