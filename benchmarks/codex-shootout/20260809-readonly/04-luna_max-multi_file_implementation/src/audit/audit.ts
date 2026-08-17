import { AuditEvent } from "./types";
export function audit(event: AuditEvent): string { return JSON.stringify(event); }
