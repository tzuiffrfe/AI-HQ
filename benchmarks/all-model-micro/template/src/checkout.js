const { RULES } = require("./rules");
const { calculateRates } = require("./discounts");

function roundCurrency(value) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

function priceAfterDiscounts(total, discounts = []) {
  if (typeof total !== "number" || !Number.isFinite(total) || total < 0) {
    throw new TypeError("total must be a finite non-negative number");
  }
  const { promotionRate, loyaltyRate } = calculateRates(discounts);
  // BUG: the promotion cap is incorrectly applied to loyalty as well.
  const combinedRate = Math.min(RULES.promotionCap, promotionRate + loyaltyRate);
  return roundCurrency(total * (1 - combinedRate));
}

module.exports = { priceAfterDiscounts, roundCurrency };
