import { isEnabled } from "../domain/featureFlag";
test("enabled flag", () => expect(isEnabled({ enabled: true })).toBe(true));
