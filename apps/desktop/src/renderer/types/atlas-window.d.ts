import type { AtlasBridge } from "@atlas/shared";

declare global {
  interface Window {
    atlas: AtlasBridge;
  }
}

export {};
