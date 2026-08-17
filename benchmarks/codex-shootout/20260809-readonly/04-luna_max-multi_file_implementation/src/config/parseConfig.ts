export function parseConfig(value: unknown): Record<string, boolean> { return value && typeof value === "object" ? value as Record<string, boolean> : {}; }
