const assert = require("node:assert/strict");
const { decideCampaign } = require("../src");

const basic = decideCampaign([
  { id: "a", actor: "club", kind: "activate", at: 0, priority: 1, expiresAt: 10 }
], 5);
assert.equal(basic.club.eventId, "a");
assert.equal(basic.club.status, "active");

const priority = decideCampaign([
  { id: "low", actor: "club", kind: "activate", at: 0, priority: 1, expiresAt: 10 },
  { id: "high", actor: "club", kind: "activate", at: 1, priority: 2, expiresAt: 10 }
], 5);
assert.equal(priority.club.eventId, "high");

const expired = decideCampaign([
  { id: "a", actor: "club", kind: "activate", at: 0, priority: 1, expiresAt: 5 }
], 5);
assert.equal(expired.club, undefined);

console.log("PUBLIC_TESTS_OK");
