import { MemoryFeatureAdapter } from "../src/adapters/memoryFeatureAdapter";
test("adapter reads default", async () => expect(await new MemoryFeatureAdapter().read("new-dashboard")).toBe(true));
