const assert = require("node:assert/strict");
const { formatReceipt } = require("../src");

assert.equal(formatReceipt(0, []), "$0.00");
assert.equal(formatReceipt(10, [{ kind: "campaign", percent: 0.20 }]), "$8.00");
console.log("RECEIPT_TESTS_OK");
