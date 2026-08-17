import { rules } from "./rules";

export type Discount = { kind: "coupon" | "campaign"; percent: number };
export function applyPromotion(total: number, coupon?: Discount, campaign?: Discount): number {
  const discounts = [coupon, campaign].filter(Boolean) as Discount[];
  const percent = rules.stackable
    ? 1 - discounts.reduce((remaining, discount) => remaining * (1 - discount.percent), 1)
    : discounts.reduce((sum, discount) => sum + discount.percent, 0);

  return total * (1 - Math.min(percent, rules.maxPercent));
}
