const { RULES, isPromotion } = require("./rules");

function normalizeDiscount(discount) {
  if (!discount || !RULES.acceptedKinds.includes(discount.kind)) return null;
  if (typeof discount.percent !== "number" || !Number.isFinite(discount.percent)) return null;
  if (discount.percent <= 0) return null;
  return { kind: discount.kind, percent: discount.percent };
}

function calculateRates(discounts = []) {
  const normalized = Array.isArray(discounts)
    ? discounts.map(normalizeDiscount).filter(Boolean)
    : [];
  const promotionRate = Math.min(
    RULES.promotionCap,
    normalized.filter((discount) => isPromotion(discount.kind))
      .reduce((sum, discount) => sum + discount.percent, 0)
  );
  const loyaltyRate = Math.min(
    RULES.loyaltyCap,
    normalized.filter((discount) => discount.kind === "loyalty")
      .reduce((sum, discount) => sum + discount.percent, 0)
  );
  return { promotionRate, loyaltyRate };
}

module.exports = { calculateRates, normalizeDiscount };
