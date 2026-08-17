import { routeDecision } from "../useCases/routeDecision";

export async function route(adapter: Parameters<typeof routeDecision>[0]) {
  return (await routeDecision(adapter)).path;
}
