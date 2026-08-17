import { route } from "../src/routes/route";
import { routeDecision } from "../src/useCases/routeDecision";

test.each([
  [true, "/dashboard"],
  [false, "/home"],
])("routes new-dashboard=%s with an audit event", async (enabled, path) => {
  let reads = 0;
  const adapter = {
    async read(name: string) {
      reads += 1;
      expect(name).toBe("new-dashboard");
      return enabled;
    },
  };

  await expect(routeDecision(adapter)).resolves.toEqual({
    path,
    audit: { name: "new-dashboard", enabled },
  });
  expect(reads).toBe(1);
});

test("route preserves its string return API", async () => {
  const adapter = { async read() { return false; } };

  await expect(route(adapter)).resolves.toBe("/home");
});
