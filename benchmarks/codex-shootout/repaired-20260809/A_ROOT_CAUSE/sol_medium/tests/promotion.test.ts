import { applyPromotion } from "../src/promotion/applyPromotion";
test("does not double apply overlapping percentage discounts", () => {
  expect(applyPromotion(100, { kind: "coupon", percent: 0.1 }, { kind: "campaign", percent: 0.2 })).toBe(70);
});

test("caps the combined discount at the configured maximum", () => {
  expect(applyPromotion(100, { kind: "coupon", percent: 0.2 }, { kind: "campaign", percent: 0.2 })).toBe(70);
});
