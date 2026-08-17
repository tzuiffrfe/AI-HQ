const { normalizeEvent, compareEvents } = require("./normalize");

const replayState = new Map();

function decideCampaign(events = [], now = 0) {
  const normalized = events
    .map((event, index) => normalizeEvent(event, index))
    .filter(Boolean)
    .sort((a, b) => b.priority - a.priority);

  for (const event of normalized) {
    if (event.at > now) continue;
    if (event.kind === "activate") {
      replayState.set(event.id, { ...event, active: true });
    } else if (event.kind === "expire" || event.kind === "supersede") {
      const target = replayState.get(event.targetId);
      if (target) target.active = false;
    } else if (event.kind === "renew") {
      const target = replayState.get(event.targetId);
      if (target) target.expiresAt = event.expiresAt;
    }
  }

  const decisions = {};
  for (const target of replayState.values()) {
    if (!target.active || target.at > now || now >= target.expiresAt) continue;
    const current = decisions[target.actor];
    if (!current || target.priority > current.priority) {
      decisions[target.actor] = {
        actor: target.actor,
        eventId: target.id,
        priority: target.priority,
        at: target.at,
        expiresAt: target.expiresAt,
        status: "active"
      };
    }
  }
  return decisions;
}

module.exports = { decideCampaign };
