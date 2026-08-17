export type Flag = { enabled: boolean };
export function isEnabled(flag: Flag): boolean { return flag.enabled; }
