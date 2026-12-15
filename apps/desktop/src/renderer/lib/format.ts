/** Small formatting helpers for download progress display. */

const UNITS = ["B", "KB", "MB", "GB", "TB"] as const;

export function formatBytes(value: number): string {
  if (!Number.isFinite(value) || value < 0) {
    return "0 B";
  }
  let size = value;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < UNITS.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  const decimals = unitIndex === 0 ? 0 : 1;
  return `${size.toFixed(decimals)} ${UNITS[unitIndex]}`;
}

export function formatProgress(receivedBytes: number, totalBytes: number | null): string {
  if (totalBytes === null || totalBytes <= 0) {
    return formatBytes(receivedBytes);
  }
  return `${formatBytes(receivedBytes)} of ${formatBytes(totalBytes)}`;
}

export function progressPercent(receivedBytes: number, totalBytes: number | null): number {
  if (totalBytes === null || totalBytes <= 0) {
    return 0;
  }
  return Math.min(100, Math.round((receivedBytes / totalBytes) * 100));
}
