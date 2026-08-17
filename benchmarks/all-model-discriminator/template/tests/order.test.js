const assert = require("node:assert/strict");
const { decideCampaign } = require("../src");

const events = [
  { id: "a", actor: "club", kind: "activate", at: 0, priority: 1, expiresAt: 10 },
  { id: "b", actor: "club", kind: "activate", at: 1, priority: 2, expiresAt: 10 }
];
assert.deepEqual(decideCampaign(events, 5), decideCampaign([...events].reverse(), 5));
console.log("ORDER_TESTS_OK");
