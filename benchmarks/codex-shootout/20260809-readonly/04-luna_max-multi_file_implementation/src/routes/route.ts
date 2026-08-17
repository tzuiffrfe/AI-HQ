import { dashboardVisible } from "../useCases/dashboardVisible";
export async function route(adapter: Parameters<typeof dashboardVisible>[0]) { return dashboardVisible(adapter) ? "/dashboard" : "/home"; }
