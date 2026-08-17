import { Flag } from "./featureFlag";
export function renderFlag(flag: Flag): string { return flag.enabled ? "on" : "off"; }
