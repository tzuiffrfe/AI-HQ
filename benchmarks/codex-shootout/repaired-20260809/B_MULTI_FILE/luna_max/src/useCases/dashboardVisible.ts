import { getFlag } from "../services/getFlag";
export async function dashboardVisible(adapter: Parameters<typeof getFlag>[0]) { return getFlag(adapter, "new-dashboard"); }
