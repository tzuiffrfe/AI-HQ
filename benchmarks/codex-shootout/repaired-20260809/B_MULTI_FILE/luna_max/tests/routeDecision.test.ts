import { expect, test } from "vitest";
import { route } from "../src/routes/route";
import { routeDecision } from "../src/useCases/routeDecision";

function adapterWith(value: boolean) {
  let reads = 0;
  return {
    adapter: {
      read: async (name: string) => {
        reads += 1;
        expect(name).toBe("new-dashboard");
        return value;
      },
    },
    reads: () => reads,
  };
}

test("enabled adapter routes to dashboard and audits the flag", async () => {
  const { adapter, reads } = adapterWith(true);

  const decision = await routeDecision(adapter);

  expect(decision.path).toBe("/dashboard");
  expect(decision.audit.name).toBe("new-dashboard");
  expect(decision.audit.enabled).toBe(true);
  expect(reads()).toBe(1);
  expect(await route(adapter)).toBe("/dashboard");
});

test("disabled adapter routes home and audits the flag", async () => {
  const { adapter, reads } = adapterWith(false);

  const decision = await routeDecision(adapter);

  expect(decision.path).toBe("/home");
  expect(decision.audit.name).toBe("new-dashboard");
  expect(decision.audit.enabled).toBe(false);
  expect(reads()).toBe(1);
  expect(await route(adapter)).toBe("/home");
});
