import { statusLabel } from "../src/ui/statusLabel";
test("status label", () => expect(statusLabel(true)).toBe("Enabled"));
