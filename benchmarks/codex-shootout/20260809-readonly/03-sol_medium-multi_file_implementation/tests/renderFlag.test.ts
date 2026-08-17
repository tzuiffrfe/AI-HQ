import { renderFlag } from "../src/domain/renderFlag";
test("renders off", () => expect(renderFlag({ enabled: false })).toBe("off"));
