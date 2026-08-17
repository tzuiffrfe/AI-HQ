import { rules } from "./rules";

export type Discount = { kind: "coupon" | "campaign"; percent: number };
export function applyPromotion(total: number, coupon?: Discount, campaign?: Discount): number {
  const discounts = [coupon, campaign].filter(Boolean) as Discount[];
  const discountPercent = rules.stackable
    ? discounts.reduce((combined, discount) => combined + discount.percent - combined * discount.percent, 0)
    : discounts.reduce((combined, discount) => combined + discount.percent, 0);
  return total * (1 - Math.min(discountPercent, rules.maxPercent));
}
