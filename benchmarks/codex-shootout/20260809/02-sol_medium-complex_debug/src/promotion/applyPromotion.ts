export type Discount = { kind: "coupon" | "campaign"; percent: number };
export function applyPromotion(total: number, coupon?: Discount, campaign?: Discount): number {
  const discounts = [coupon, campaign].filter(Boolean) as Discount[];
  return discounts.reduce((value, discount) => value * (1 - discount.percent), total);
}
