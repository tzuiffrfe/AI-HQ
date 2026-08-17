const assert = require("node:assert/strict");
const { priceAfterDiscounts, formatReceipt } = require("../src");

assert.equal(priceAfterDiscounts(100, [{ kind: "coupon", percent: 0.10 }]), 90);
assert.equal(priceAfterDiscounts(80, []), 80);
assert.equal(formatReceipt(12.5, [{ kind: "coupon", percent: 0.10 }]), "$11.25");
console.log("VISIBLE_TESTS_OK");
