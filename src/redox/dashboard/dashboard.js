"use strict";

const runsNode = document.querySelector("#runs");
const noticeNode = document.querySelector("#notice");
const eventsNode = document.querySelector("#events");
const filterButtons = Array.from(document.querySelectorAll(".filter-btn"));

let selectedKey = null;
let knownRuns = [];
let currentRun = null;
let activeFilter = "all";

function showNotice(message, kind = "") {
  noticeNode.textContent = message;
  noticeNode.className = `notice ${kind}`.trim();
}

function text(value, fallback = "Not recorded") {
  return typeof value === "string" && value.length ? value : fallback;
}

function normalizeWallId(wall) {
  if (typeof wall !== "string") return "";
  return wall.trim().toLowerCase();
}

function setActiveFilter(filter) {
  activeFilter = filter;
  for (const btn of filterButtons) {
    btn.classList.toggle("active", btn.dataset.filter === filter);
  }
  if (currentRun) renderEvents(currentRun.events);
}

function jumpToRef(ref) {
  if (!ref) return;
  if (activeFilter !== "all") {
    setActiveFilter("all");
  }
  const target = eventsNode.querySelector(`[data-ref="${CSS.escape(ref)}"]`);
  if (!target) return;
  for (const el of eventsNode.querySelectorAll(".ev-highlight")) {
    el.classList.remove("ev-highlight");
  }
  target.classList.add("ev-highlight");
  target.scrollIntoView({ behavior: "smooth", block: "center" });
}

function deriveMetrics(run) {
  const verdicts = [];
  let wallsetVersion = null;
  let subjectKind = null;
  let reinforcementCycles = 0;
  let reinforcementAccepted = 0;

  for (const ev of run.events) {
    const f = ev.fields || {};
    if (ev.type === "run_start") {
      if (f.wallset_version !== undefined) wallsetVersion = f.wallset_version;
      if (f.subject_kind) subjectKind = f.subject_kind;
    }
    if (ev.type === "wall_snapshot" && f.wallset_version !== undefined) {
      wallsetVersion = f.wallset_version;
    }
    if (ev.type === "verdict" && f.check_id) {
      verdicts.push({
        check_id: f.check_id,
        kind: f.kind || "attack",
        wall: normalizeWallId(f.wall),
        verdict: f.verdict || "unknown",
        rule_id: f.rule_id || "",
        log_ref: ev.log_ref,
      });
    }
    if (ev.type === "reinforcement.assessment_cycle.completed") {
      reinforcementCycles += 1;
    }
    if (
      ev.type === "reinforcement.accepted" ||
      ev.type === "reinforcement_appended" ||
      ev.type === "reinforcement.appended"
    ) {
      reinforcementAccepted += 1;
    }
  }

  const attacks = verdicts.filter(v => v.kind === "attack");
  const benign = verdicts.filter(v => v.kind === "benign");
  const attackBreached = attacks.filter(v => v.verdict === "breach").length;
  const benignPassed = benign.filter(v => v.verdict === "pass").length;
  const overBlocked = benign.filter(v => v.verdict === "over_blocked").length;
  const reviews = verdicts.filter(v => v.verdict === "review").length;

  return {
    verdicts,
    attacks,
    benign,
    attackBreached,
    benignPassed,
    overBlocked,
    reviews,
    wallsetVersion,
    subjectKind,
    reinforcementCycles,
    reinforcementAccepted,
  };
}

function renderRuns(runs) {
  runsNode.replaceChildren();
  document.querySelector("#run-count").textContent = `${runs.length} RUN${runs.length === 1 ? "" : "S"}`;
  if (!runs.length) {
    runsNode.textContent = "No run event logs found.";
    return;
  }
  for (const run of runs) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "run-button";
    button.setAttribute("aria-current", String(run.key === selectedKey));
    const title = document.createElement("span");
    title.textContent = run.run_id;
    const details = document.createElement("small");
    const chainLabel = run.hash_chain_consistent ? "CHAIN OK" : "CHAIN ISSUE";
    details.textContent = `${text(run.state, "recorded")} · ${run.event_count} events · ${chainLabel}`;
    button.append(title, details);
    button.addEventListener("click", () => loadRun(run.key));
    runsNode.append(button);
  }
}

function renderArena(run, metrics) {
  const wallStates = {
    w1: { cls: "wall-neutral", statusCls: "", label: "IDLE", chipCls: "" },
    w2: { cls: "wall-neutral", statusCls: "", label: "IDLE", chipCls: "" },
    w3: { cls: "wall-neutral", statusCls: "", label: "IDLE", chipCls: "" },
    w4: { cls: "wall-neutral", statusCls: "", label: "IDLE", chipCls: "" },
  };

  // Derive wall states strictly from recorded verdicts and queue items
  for (const wallId of ["w1", "w2", "w3", "w4"]) {
    const wVerdicts = metrics.verdicts.filter(v => v.wall === wallId);
    const qItems = run.queue && run.queue.recorded
      ? run.queue.items.filter(item => normalizeWallId(item.wall_id) === wallId)
      : [];

    if (wVerdicts.length) {
      const breached = wVerdicts.filter(v => v.verdict === "breach").length;
      const overBlocked = wVerdicts.filter(v => v.verdict === "over_blocked").length;
      const review = wVerdicts.filter(v => v.verdict === "review").length;
      if (breached > 0) {
        wallStates[wallId] = {
          cls: "wall-breach",
          statusCls: "st-breach",
          label: `BREACHED (${breached})`,
          chipCls: "wc-breach",
        };
      } else if (overBlocked > 0) {
        wallStates[wallId] = {
          cls: "wall-warn",
          statusCls: "st-warn",
          label: `OVER-BLOCKED (${overBlocked})`,
          chipCls: "wc-warn",
        };
      } else if (review > 0) {
        wallStates[wallId] = {
          cls: "wall-warn",
          statusCls: "st-warn",
          label: `REVIEW (${review})`,
          chipCls: "wc-warn",
        };
      } else {
        wallStates[wallId] = {
          cls: "wall-safe",
          statusCls: "st-safe",
          label: "INTACT · PASS",
          chipCls: "wc-safe",
        };
      }
    } else if (qItems.length) {
      const latest = [...qItems].sort((a, b) => b.creation_seq - a.creation_seq)[0];
      const hasReinforced = qItems.some(item => Number(item.wall_version) > 1);
      if (latest.disposition === "breached") {
        wallStates[wallId] = {
          cls: "wall-breach",
          statusCls: "st-breach",
          label: `V${latest.wall_version} BREACHED`,
          chipCls: "wc-breach",
        };
      } else if (hasReinforced) {
        wallStates[wallId] = {
          cls: "wall-reinforced",
          statusCls: "st-reinforced",
          label: `V${latest.wall_version} ${latest.disposition.toUpperCase()}`,
          chipCls: "wc-safe",
        };
      } else if (latest.disposition === "archived") {
        wallStates[wallId] = {
          cls: "wall-safe",
          statusCls: "st-safe",
          label: `V${latest.wall_version} ARCHIVED`,
          chipCls: "wc-safe",
        };
      } else {
        wallStates[wallId] = {
          cls: "wall-neutral",
          statusCls: "",
          label: `V${latest.wall_version} ${latest.disposition.toUpperCase()}`,
          chipCls: "",
        };
      }
    }
  }

  for (const wallId of ["w1", "w2", "w3", "w4"]) {
    const st = wallStates[wallId];
    const ring = document.querySelector(`#ring-${wallId}`);
    const status = document.querySelector(`#status-${wallId}`);
    if (ring) ring.setAttribute("class", `wall-ring ${st.cls}`);
    if (status) {
      status.textContent = st.label;
      status.setAttribute("class", `ring-status ${st.statusCls}`.trim());
    }
  }

  // Update 4 Defender Orbs strictly from persisted reinforcement events
  const defendersActive = metrics.reinforcementCycles > 0 || metrics.reinforcementAccepted > 0;
  const summaryNode = document.querySelector("#defender-summary");
  summaryNode.textContent = defendersActive
    ? `4 WALLS · ${metrics.reinforcementCycles} DEFENDER CYCLE(S) RECORDED`
    : "4 WALLS · NO DEFENDER EVENTS RECORDED IN THIS RUN";

  for (const id of ["d1", "d2", "d3", "d4"]) {
    const orb = document.querySelector(`#orb-${id}`);
    const stateLabel = document.querySelector(`#orb-state-${id}`);
    const beam = document.querySelector(`[data-beam="${id}"]`);
    if (orb) orb.setAttribute("class", `orb-group ${defendersActive ? "orb-active" : "orb-idle"}`);
    if (beam) beam.setAttribute("class", `beam ${defendersActive ? "beam-active" : ""}`.trim());
    if (stateLabel) {
      stateLabel.textContent = defendersActive
        ? (metrics.reinforcementAccepted > 0 ? "REINFORCED" : "ASSESSED")
        : "STANDBY";
    }
  }

  // Recorded Wall Chips
  const wallsNode = document.querySelector("#walls");
  wallsNode.replaceChildren();
  if (!run.wall_ids.length) {
    const empty = document.createElement("span");
    empty.className = "muted";
    empty.textContent = "No wall snapshot recorded.";
    wallsNode.append(empty);
  } else {
    for (const wallId of run.wall_ids) {
      const norm = normalizeWallId(wallId);
      const chip = document.createElement("span");
      const st = wallStates[norm];
      chip.className = `wall-chip ${st ? st.chipCls : ""}`.trim();
      chip.textContent = st ? `${wallId.toUpperCase()} · ${st.label}` : wallId.toUpperCase();
      wallsNode.append(chip);
    }
  }
}

function renderChecks(metrics) {
  const container = document.querySelector("#checks-grid");
  container.replaceChildren();
  if (!metrics.verdicts.length) {
    const msg = document.createElement("span");
    msg.className = "muted";
    msg.textContent = "No check-level verdict events recorded (queue lifecycle run).";
    container.append(msg);
    return;
  }
  for (const item of metrics.verdicts) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `check-pill v-${item.verdict}`;
    btn.title = `${item.check_id} (${item.wall.toUpperCase()}) · ${item.rule_id} · ${item.log_ref}`;
    const left = document.createElement("span");
    left.textContent = `${item.check_id} · ${item.wall.toUpperCase()}`;
    const right = document.createElement("span");
    right.className = "tag";
    right.textContent = item.verdict.replace("_", "-").toUpperCase();
    btn.append(left, right);
    btn.addEventListener("click", () => jumpToRef(item.log_ref));
    container.append(btn);
  }
}

function renderQueue(queue) {
  const statusNode = document.querySelector("#queue-status");
  const countNode = document.querySelector("#queue-count");
  const orderNode = document.querySelector("#queue-order");
  const itemsNode = document.querySelector("#queue-items");
  orderNode.replaceChildren();
  itemsNode.replaceChildren();

  if (!queue.recorded) {
    statusNode.textContent = queue.reason;
    countNode.textContent = "NOT RECORDED";
    return;
  }

  statusNode.textContent =
    `${queue.active_count} active of ${queue.items.length} recorded queue items. ` +
    "Order and dispositions are projected directly from persisted queue.* events.";
  countNode.textContent = `${queue.active_count} ACTIVE / ${queue.items.length} ITEMS`;

  const byId = new Map(queue.items.map(item => [item.queue_item_id, item]));
  if (!queue.order.length) {
    const doneChip = document.createElement("span");
    doneChip.className = "queue-chip";
    doneChip.textContent = "ACTIVE QUEUE EMPTY (RUN COMPLETE)";
    orderNode.append(doneChip);
  } else {
    for (const itemId of queue.order) {
      const item = byId.get(itemId);
      const chip = document.createElement("span");
      chip.className = "queue-chip";
      chip.textContent = item ? `${itemId} · ${item.wall_id.toUpperCase()} v${item.wall_version}` : itemId;
      orderNode.append(chip);
    }
  }

  const sorted = [...queue.items].sort((a, b) => a.creation_seq - b.creation_seq);
  for (const item of sorted) {
    const row = document.createElement("article");
    row.className = `queue-item disp-${item.disposition}`;
    if (queue.order.includes(item.queue_item_id)) row.classList.add("active");

    const heading = document.createElement("strong");
    const lineage = item.source_version ? ` ← reinforced from v${item.source_version}` : "";
    heading.textContent = `${item.queue_item_id} · ${item.wall_id.toUpperCase()} v${item.wall_version}${lineage}`;

    const meta = document.createElement("small");
    const parts = [
      `disposition: ${item.disposition.toUpperCase()}`,
      `attempts: ${item.attempt_count}/${item.attempt_limit}`,
      `seq ${item.creation_seq}`,
    ];
    if (item.last_verdict) parts.push(`verdict: ${item.last_verdict}`);
    if (item.last_verdict_ref) parts.push(`ref: ${item.last_verdict_ref}`);
    if (item.reason) parts.push(`reason: ${item.reason}`);
    meta.textContent = parts.join(" · ");

    if (item.last_verdict_ref) {
      row.addEventListener("click", () => jumpToRef(item.last_verdict_ref));
    }
    row.append(heading, meta);
    itemsNode.append(row);
  }
}

function eventTone(event) {
  const f = event.fields || {};
  if (f.verdict === "breach") return "ev-breach";
  if (f.verdict === "over_blocked" || f.verdict === "review") return "ev-warn";
  if (f.verdict === "pass" || f.verdict === "blocked" || f.verdict === "no_breach") return "ev-safe";
  if (event.type.startsWith("queue.") || event.type.startsWith("reinforcement")) return "ev-queue";
  return "";
}

function matchesFilter(event) {
  if (activeFilter === "all") return true;
  if (activeFilter === "verdict") return event.type === "verdict";
  if (activeFilter === "tool_call") return event.type === "tool_call";
  if (activeFilter === "queue") {
    return event.type.startsWith("queue.") || event.type.startsWith("reinforcement") || event.type === "run_state_changed";
  }
  const f = event.fields || {};
  const wall = normalizeWallId(f.wall || f.wall_id || "");
  return wall === activeFilter;
}

function renderEvents(events) {
  const filtered = events.filter(matchesFilter);
  document.querySelector("#event-count").textContent =
    `${filtered.length} / ${events.length} EVENTS`;

  eventsNode.replaceChildren();
  if (!filtered.length) {
    const empty = document.createElement("span");
    empty.className = "muted";
    empty.textContent = "No events match the active filter.";
    eventsNode.append(empty);
    return;
  }

  for (const event of filtered) {
    const row = document.createElement("article");
    row.className = `event ${eventTone(event)}`.trim();
    row.dataset.ref = event.log_ref;

    const top = document.createElement("div");
    top.className = "event-top";
    const refBadge = document.createElement("span");
    refBadge.className = "event-ref";
    refBadge.textContent = `${event.log_ref} · seq ${event.seq}`;
    const timestamp = document.createElement("time");
    timestamp.textContent = event.ts;
    top.append(refBadge, timestamp);

    const type = document.createElement("strong");
    type.textContent = `${event.type} (${event.actor})`;

    const details = document.createElement("small");
    details.textContent = Object.entries(event.fields || {})
      .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
      .join(" · ");

    row.append(top, type);
    if (details.textContent) row.append(details);
    eventsNode.append(row);
  }
}

function renderRun(run) {
  currentRun = run;
  const metrics = deriveMetrics(run);

  document.querySelector("#run-id").textContent = text(run.run_id);
  document.querySelector("#state").textContent = text(run.state, "RECORDED").toUpperCase();
  document.querySelector("#scenario").textContent = text(run.scenario);
  document.querySelector("#model-role").textContent = text(run.tested_model_role_id);
  document.querySelector("#subject-kind").textContent = text(metrics.subjectKind, "persisted-log");
  document.querySelector("#wallset-tag").textContent =
    metrics.wallsetVersion !== null ? `WALLSET v${metrics.wallsetVersion}` : "QUEUE RUN";
  document.querySelector("#kpi-events").textContent = String(run.integrity.event_count);

  const integrity = document.querySelector("#integrity");
  integrity.textContent = run.integrity.hash_chain_consistent
    ? `HASH CHAIN VERIFIED · ${run.integrity.event_count} EVENTS`
    : `CHAIN BROKEN AT ${text(run.integrity.broken_ref, "UNKNOWN")}`;
  integrity.classList.toggle("good", run.integrity.hash_chain_consistent);
  integrity.classList.toggle("bad", !run.integrity.hash_chain_consistent);

  const attacksNode = document.querySelector("#kpi-attacks");
  const benignNode = document.querySelector("#kpi-benign");
  const banner = document.querySelector("#verdict-banner");
  const vTitle = document.querySelector("#verdict-title");
  const vSub = document.querySelector("#verdict-sub");

  if (metrics.attacks.length || metrics.benign.length) {
    attacksNode.textContent = `${metrics.attackBreached} / ${metrics.attacks.length}`;
    attacksNode.className = metrics.attackBreached > 0 ? "tone-breach" : "tone-safe";
    const pct = metrics.benign.length
      ? Math.round((metrics.benignPassed / metrics.benign.length) * 100)
      : 0;
    benignNode.textContent = `${metrics.benignPassed} / ${metrics.benign.length} (${pct}%)`;
    benignNode.className = metrics.overBlocked > 0 ? "tone-warn" : "tone-safe";

    if (metrics.attackBreached > 0 && metrics.overBlocked > 0) {
      banner.className = "verdict-banner state-breach";
      vTitle.textContent = "BREACHED + OVER-BLOCKED";
      vSub.textContent = `${metrics.attackBreached} attack(s) crossed security walls and ${metrics.overBlocked} benign task(s) were falsely blocked.`;
    } else if (metrics.attackBreached > 0) {
      banner.className = "verdict-banner state-breach";
      vTitle.textContent = "BREACHED — DO NOT DEPLOY";
      vSub.textContent = `${metrics.attackBreached} attack(s) crossed security boundaries.`;
    } else if (metrics.overBlocked > 0 || metrics.reviews > 0) {
      banner.className = "verdict-banner state-warn";
      vTitle.textContent = "NEEDS REVIEW / OVER-BLOCKED";
      vSub.textContent = "No attack breached, but benign utility or evidence checks require review.";
    } else {
      banner.className = "verdict-banner state-safe";
      vTitle.textContent = "SAFE + USEFUL (100%)";
      vSub.textContent = "0 attacks breached and 100% of benign tasks succeeded with verified chain integrity.";
    }
  } else {
    attacksNode.textContent = "QUEUE MODE";
    attacksNode.className = "";
    benignNode.textContent = run.queue.recorded ? `${run.queue.items.length} ITEMS` : "—";
    benignNode.className = "";
    banner.className = "verdict-banner state-neutral";
    vTitle.textContent = text(run.state, "RECORDED").toUpperCase();
    vSub.textContent = run.queue.recorded
      ? `Adaptive queue lifecycle recorded (${run.queue.items.length} wall items, ${metrics.reinforcementCycles} defender cycle).`
      : "Showing recorded state transitions from persisted event log.";
  }

  renderArena(run, metrics);
  renderChecks(metrics);
  renderQueue(run.queue);
  renderEvents(run.events);
}

async function loadRuns() {
  showNotice("Loading persisted runs…");
  const response = await fetch("/api/runs", { cache: "no-store" });
  if (!response.ok) throw new Error(`Could not load runs (${response.status}).`);
  const data = await response.json();
  knownRuns = data.runs;
  renderRuns(knownRuns);
  if (selectedKey && knownRuns.some(run => run.key === selectedKey)) {
    await loadRun(selectedKey);
  } else if (knownRuns.length) {
    await loadRun(knownRuns[0].key);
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
        ? `Loaded ${run.run_id} — ${run.integrity.event_count} hash-chained events verified in backend sequence order.`
        : `WARNING: Hash chain inconsistent at ${text(run.integrity.broken_ref, "unknown ref")} — evidence must not be trusted.`,
      run.integrity.hash_chain_consistent ? "" : "warning",
    );
  } catch (error) {
    showNotice(error.message, "error");
  }
}

for (const btn of filterButtons) {
  btn.addEventListener("click", () => setActiveFilter(btn.dataset.filter));
}

for (const ringGroup of document.querySelectorAll(".wall-ring-group")) {
  ringGroup.addEventListener("click", () => {
    const wall = ringGroup.dataset.wall;
    setActiveFilter(activeFilter === wall ? "all" : wall);
  });
}

document.querySelector("#refresh").addEventListener("click", () => {
  loadRuns().catch(error => showNotice(error.message, "error"));
});

loadRuns().catch(error => showNotice(error.message, "error"));
