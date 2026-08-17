import type { AuditEvent } from "../audit/types";
import { dashboardVisible } from "./dashboardVisible";

export async function routeDecision(
  adapter: Parameters<typeof dashboardVisible>[0],
): Promise<{ path: "/dashboard" | "/home"; audit: AuditEvent }> {
  const enabled = await dashboardVisible(adapter);

  return {
    path: enabled ? "/dashboard" : "/home",
    audit: { name: "new-dashboard", enabled },
  };
}
