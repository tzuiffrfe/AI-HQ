import { featureName } from "../src/services/featureName";
test("normalizes names", () => expect(featureName(" New-Dashboard ")).toBe("new-dashboard"));
