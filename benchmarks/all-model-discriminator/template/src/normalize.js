const { DEFAULT_DURATION, EVENT_KINDS } = require("./rules");

function normalizeEvent(input, index) {
  if (!input || typeof input !== "object") return null;
  if (typeof input.id !== "string" || input.id.length === 0) return null;
  if (typeof input.actor !== "string" || input.actor.length === 0) return null;
  if (!EVENT_KINDS.includes(input.kind)) return null;
  if (!Number.isFinite(input.at)) return null;
  const priority = input.priority === undefined ? 0 : input.priority;
  if (!Number.isFinite(priority)) return null;
  const sequence = Number.isFinite(input.sequence) ? input.sequence : index;
  const event = {
    id: input.id,
    actor: input.actor,
    kind: input.kind,
    at: input.at,
    priority,
    sequence
  };
  if (input.targetId !== undefined) event.targetId = input.targetId;
  if (input.expiresAt !== undefined) event.expiresAt = input.expiresAt;
  if (event.kind === "activate" && event.expiresAt === undefined) {
    event.expiresAt = event.at + DEFAULT_DURATION;
  }
  if (event.expiresAt !== undefined && !Number.isFinite(event.expiresAt)) return null;
  return event;
}

function compareEvents(a, b) {
  return a.at - b.at || a.sequence - b.sequence || a.id.localeCompare(b.id);
}

module.exports = { normalizeEvent, compareEvents };
