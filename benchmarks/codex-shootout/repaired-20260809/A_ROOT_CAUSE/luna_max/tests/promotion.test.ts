import { applyPromotion } from "../src/promotion/applyPromotion";
import { rules } from "../src/promotion/rules";

test("combines fractional promotions without multiplicative stacking", () => {
  expect(applyPromotion(100, { kind: "coupon", percent: 0.1 }, { kind: "campaign", percent: 0.2 })).toBe(70);
});

test("caps combined non-stackable discounts at the configured maximum", () => {
  expect(rules.maxPercent).toBe(0.3);
  expect(rules.stackable).toBe(false);
  expect(applyPromotion(100, { kind: "coupon", percent: 0.2 }, { kind: "campaign", percent: 0.2 })).toBe(70);
});
