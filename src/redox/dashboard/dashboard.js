"use strict";

const runsNode = document.querySelector("#runs");
const noticeNode = document.querySelector("#notice");
let selectedKey = null;
let knownRuns = [];

function showNotice(message, kind = "") {
  noticeNode.textContent = message;
  noticeNode.className = `notice ${kind}`.trim();
}

function text(value, fallback = "Not recorded") {
  return typeof value === "string" && value.length ? value : fallback;
}

function renderRuns(runs) {
  runsNode.replaceChildren();
  if (!runs.length) {
    runsNode.textContent = "No run event logs found.";
    return;
  }
  for (const run of runs) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "run-button";
    button.setAttribute("aria-current", String(run.key === selectedKey));
    button.textContent = run.run_id;
    const details = document.createElement("small");
    details.textContent = `${text(run.state)} / ${run.event_count} stored events`;
    button.append(details);
    button.addEventListener("click", () => loadRun(run.key));
    runsNode.append(button);
  }
}

function renderRun(run) {
  document.querySelector("#run-id").textContent = text(run.run_id);
  document.querySelector("#state").textContent = text(run.state);
  document.querySelector("#scenario").textContent = text(run.scenario);
  document.querySelector("#model-role").textContent = text(run.tested_model_role_id);
  const integrity = document.querySelector("#integrity");
  integrity.textContent = run.integrity.hash_chain_consistent
    ? "CHAIN CONSISTENT"
    : `CHAIN ISSUE ${text(run.integrity.broken_ref, "")}`;
  integrity.classList.toggle("bad", !run.integrity.hash_chain_consistent);

  const wallsNode = document.querySelector("#walls");
  wallsNode.replaceChildren();
  if (!run.wall_ids.length) {
    wallsNode.textContent = "No wall snapshot recorded.";
  } else {
    for (const wallId of run.wall_ids) {
      const chip = document.createElement("span");
      chip.className = "wall-chip";
      chip.textContent = wallId;
      wallsNode.append(chip);
    }
  }

  document.querySelector("#queue-status").textContent = run.queue.recorded
    ? "Queue events are recorded; no queue-item projection is configured."
    : run.queue.reason;
  document.querySelector("#event-count").textContent =
    `${run.events.length} PROJECTED EVENTS`;

  const eventsNode = document.querySelector("#events");
  eventsNode.replaceChildren();
  if (!run.events.length) {
    eventsNode.textContent = "No public events are available.";
  }
  for (const event of run.events) {
    const row = document.createElement("article");
    row.className = "event";
    const timestamp = document.createElement("time");
    timestamp.textContent = event.ts;
    const type = document.createElement("strong");
    type.textContent = event.type;
    const id = document.createElement("code");
    id.textContent = `${event.event_id} / ${event.log_ref} / seq ${event.seq}`;
    const details = document.createElement("small");
    details.textContent = Object.entries(event.fields)
      .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(", ") : value}`)
      .join(" · ");
    row.append(timestamp, type, id);
    if (details.textContent) row.append(details);
    eventsNode.append(row);
  }
}

async function loadRuns() {
  showNotice("Loading persisted runs…");
  const response = await fetch("/api/runs", { cache: "no-store" });
  if (!response.ok) throw new Error(`Could not load runs (${response.status}).`);
  const data = await response.json();
  knownRuns = data.runs;
  renderRuns(knownRuns);
  if (selectedKey && knownRuns.some(run => run.key === selectedKey)) {
    await loadRun(selectedKey, false);
  } else if (knownRuns.length) {
    await loadRun(knownRuns[0].key, false);
  } else {
    selectedKey = null;
    showNotice("No persisted run event logs were found.");
  }
}

async function loadRun(key) {
  selectedKey = key;
  try {
    const response = await fetch(`/api/runs/${encodeURIComponent(key)}`, {
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`Could not load run (${response.status}).`);
    const run = await response.json();
    renderRun(run);
    renderRuns(knownRuns);
    showNotice(
      run.integrity.hash_chain_consistent
        ? "Showing recorded events in backend sequence order. Queue state is not inferred."
        : "Warning: the event hash chain is inconsistent; displayed records must not be trusted.",
      run.integrity.hash_chain_consistent ? "" : "warning",
    );
  } catch (error) {
    showNotice(error.message, "error");
  }
}

document.querySelector("#refresh").addEventListener("click", () => {
  loadRuns().catch(error => showNotice(error.message, "error"));
});

loadRuns().catch(error => showNotice(error.message, "error"));
