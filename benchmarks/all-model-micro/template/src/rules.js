const RULES = Object.freeze({
  promotionCap: 0.30,
  loyaltyCap: 0.05,
  acceptedKinds: Object.freeze(["coupon", "campaign", "loyalty"])
});

function isPromotion(kind) {
  return kind === "coupon" || kind === "campaign";
}

module.exports = { RULES, isPromotion };
