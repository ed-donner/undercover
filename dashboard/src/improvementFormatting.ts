export function formatPercent(value?: number | null): string {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

export function formatNumber(value?: number | null): string {
  return value == null ? "Not graded" : value.toFixed(2);
}

export function formatMoney(value?: number | null): string {
  return value == null ? "—" : `$${value.toFixed(4)}`;
}

export function formatSeconds(value?: number | null): string {
  return value == null ? "—" : `${value.toFixed(2)} s`;
}

export function configurationTextDiff(
  before: string,
  after: string,
  version: number,
): string {
  const oldLines = before.split("\n");
  const newLines = after.split("\n");
  let prefix = 0;
  while (
    prefix < oldLines.length &&
    prefix < newLines.length &&
    oldLines[prefix] === newLines[prefix]
  ) {
    prefix += 1;
  }
  let suffix = 0;
  while (
    suffix < oldLines.length - prefix &&
    suffix < newLines.length - prefix &&
    oldLines[oldLines.length - suffix - 1] ===
      newLines[newLines.length - suffix - 1]
  ) {
    suffix += 1;
  }
  const contextBefore = oldLines.slice(0, prefix);
  const removed = oldLines.slice(prefix, oldLines.length - suffix);
  const added = newLines.slice(prefix, newLines.length - suffix);
  const contextAfter = suffix ? oldLines.slice(oldLines.length - suffix) : [];
  return [
    `--- configuration-v${String(version)}`,
    "+++ proposed configuration",
    "@@",
    ...contextBefore.map((line) => ` ${line}`),
    ...removed.map((line) => `-${line}`),
    ...added.map((line) => `+${line}`),
    ...contextAfter.map((line) => ` ${line}`),
  ].join("\n");
}
