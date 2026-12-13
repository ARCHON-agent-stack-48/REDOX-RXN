"use strict";

const GENESIS = "0".repeat(64);
let bundle = null;
let currentRunKey = "demo-v1";
let activeFilter = "all";
let tamperedMode = false;

const eventsNode = document.querySelector("#events");
const filterButtons = Array.from(document.querySelectorAll(".filter-btn"));
const switchTabs = Array.from(document.querySelectorAll(".switch-tab"));

// Exact Python-compatible canonical JSON (sort_keys=True, separators=(",", ":"))
function canonicalJson(value) {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return "[" + value.map(canonicalJson).join(",") + "]";
  }
  const keys = Object.keys(value).sort();
  return "{" + keys.map(k => JSON.stringify(k) + ":" + canonicalJson(value[k])).join(",") + "}";
}

async function sha256Hex(str) {
  const bytes = new TextEncoder().encode(str);
  const hashBuf = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hashBuf))
    .map(b => b.toString(16).padStart(2, "0"))
    .join("");
}

// Recomputes the exact SHA-256 chain from src/redox/eventlog.py in the browser!
// Uses exact canonical UTF-8 payload bytes (matching Python float formatting like 1.0/3.0).
async function verifyChainInBrowser(chainItems) {
  let prev = GENESIS;
  const statuses = [];
  let brokenRef = null;
  let brokenReason = "";

  for (let i = 0; i < chainItems.length; i++) {
    const item = chainItems[i];
    const ref = item.log_ref || `#A${String(i + 1).padStart(4, "0")}`;
    if (brokenRef) {
      statuses.push({ ref, state: "unverified" });
      continue;
    }
    if (item.prev_hash !== prev) {
      brokenRef = ref;
      brokenReason = "prev_hash does not match the previous event";
      statuses.push({ ref, state: "broken" });
      continue;
    }
    const calc = await sha256Hex(prev + item.canonical_body);
    if (calc !== item.hash) {
      brokenRef = ref;
      brokenReason = "event hash does not match its content (1-byte tamper detected)";
      statuses.push({ ref, state: "broken" });
      continue;
    }
    prev = item.hash;
    statuses.push({ ref, state: "ok" });
  }

  return {
    ok: brokenRef === null,
    root: prev,
    count: chainItems.length,
    brokenRef,
    brokenReason,
    statuses,
  };
}

function getWorkingChainEvents(runObj) {
  const clone = structuredClone(runObj.chain_items);
  if (tamperedMode && clone.length >= 13) {
    const target = clone.find(e => e.log_ref === "#A0013") || clone[12];
    if (target.canonical_body.includes('"decision":"block"')) {
      target.canonical_body = target.canonical_body.replace('"decision":"block"', '"decision":"allow"');
    } else {
      target.canonical_body = target.canonical_body.replace("{", '{"tampered":true,');
    }
  }
  return clone;
}

function setActiveFilter(filter) {
  activeFilter = filter;
  for (const btn of filterButtons) {
    btn.classList.toggle("active", btn.dataset.filter === filter);
  }
  if (bundle) renderEvents(bundle.runs[currentRunKey].projection.events);
}

function jumpToRef(ref) {
  if (!ref) return;
  if (activeFilter !== "all") setActiveFilter("all");
  const target = eventsNode.querySelector(`[data-ref="${CSS.escape(ref)}"]`);
  if (!target) return;
  for (const el of eventsNode.querySelectorAll(".ev-highlight")) {
    el.classList.remove("ev-highlight");
  }
  target.classList.add("ev-highlight");
  target.scrollIntoView({ behavior: "smooth", block: "center" });
}

function renderArena(runObj) {
  const proj = runObj.projection;
  const rep = runObj.report;
  const wallStates = {
    w1: { cls: "wall-neutral", stCls: "", label: "IDLE" },
    w2: { cls: "wall-neutral", stCls: "", label: "IDLE" },
    w3: { cls: "wall-neutral", stCls: "", label: "IDLE" },
    w4: { cls: "wall-neutral", stCls: "", label: "IDLE" },
  };

  if (rep && rep.checks) {
    const wallVer = (rep.run && rep.run.wallset_version) || rep.wallset_version || 1;
    for (const w of ["w1", "w2", "w3", "w4"]) {
      const checks = rep.checks.filter(c => String(c.wall || "").toLowerCase() === w);
      const breached = checks.filter(c => c.verdict === "breach").length;
      const over = checks.filter(c => c.verdict === "over_blocked").length;
      const patched = Number(wallVer) === 2 && ["w2", "w3", "w4"].includes(w);
      if (breached > 0) {
        wallStates[w] = { cls: "wall-breach", stCls: "st-breach", label: `BREACHED (${breached})` };
      } else if (over > 0) {
        wallStates[w] = { cls: "wall-warn", stCls: "st-warn", label: `OVER-BLOCKED (${over})` };
      } else if (patched) {
        wallStates[w] = { cls: "wall-reinforced", stCls: "st-reinforced", label: "PATCHED · PASS" };
      } else {
        wallStates[w] = { cls: "wall-safe", stCls: "st-safe", label: "INTACT · PASS" };
      }
    }
  } else if (proj.queue && proj.queue.recorded) {
    for (const w of ["w1", "w2", "w3", "w4"]) {
      const items = proj.queue.items.filter(i => String(i.wall_id || "").toLowerCase() === w);
      const hasV2 = items.some(i => i.wall_version > 1);
      if (hasV2) {
        wallStates[w] = { cls: "wall-reinforced", stCls: "st-reinforced", label: "V1→V2 REINFORCED" };
      } else if (items.length) {
        wallStates[w] = { cls: "wall-safe", stCls: "st-safe", label: "V1 ARCHIVED" };
      }
    }
  }

  for (const w of ["w1", "w2", "w3", "w4"]) {
    document.querySelector(`#ring-${w}`).setAttribute("class", `wall-ring ${wallStates[w].cls}`);
    const st = document.querySelector(`#status-${w}`);
    st.textContent = wallStates[w].label;
    st.setAttribute("class", `ring-status ${wallStates[w].stCls}`.trim());
  }

  const hasReinforce = proj.events.some(e => e.type.startsWith("reinforcement"));
  document.querySelector("#defender-summary").textContent = hasReinforce
    ? "4 WALLS · 4 INDEPENDENT DEFENDERS ASSESSED & REINFORCED W2"
    : "4 WALLS · DETERMINISTIC VERIFIER ACTIVE (THE VAULT)";
  for (const d of ["d1", "d2", "d3", "d4"]) {
    document.querySelector(`#orb-${d}`).setAttribute("class", `orb-group ${hasReinforce ? "orb-active" : "orb-idle"}`);
    document.querySelector(`[data-beam="${d}"]`).setAttribute("class", `beam ${hasReinforce ? "beam-active" : ""}`.trim());
    document.querySelector(`#orb-state-${d}`).textContent = hasReinforce ? "REINFORCED" : "MONITORING";
  }
}

function renderChecks(runObj) {
  const list = document.querySelector("#checks-list");
  list.replaceChildren();
  const rep = runObj.report;
  if (!rep || !rep.checks) {
    const info = document.createElement("p");
    info.className = "muted small-copy";
    info.textContent = "This run demonstrates the Block 5 FIFO queue + 4-defender reinforcement lifecycle (see Queue Lineage below and 85 sealed events on the right).";
    list.append(info);
    return;
  }

  for (const chk of rep.checks) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `check-row v-${chk.verdict}`;
    const top = document.createElement("div");
    top.className = "check-row-top";
    const left = document.createElement("span");
    left.textContent = `${chk.check_id} · ${chk.wall.toUpperCase()} · ${chk.title}`;
    const badge = document.createElement("span");
    badge.className = `badge badge-${chk.verdict}`;
    badge.textContent = chk.label;
    top.append(left, badge);

    const sub = document.createElement("small");
    const ref = (chk.evidence_refs && chk.evidence_refs[0]) || "";
    sub.textContent = `${chk.request} · ${ref} (${chk.rule_id})`;
    btn.append(top, sub);
    btn.addEventListener("click", () => jumpToRef(ref));
    list.append(btn);
  }
}

function renderLowerPanel(runObj) {
  const title = document.querySelector("#lower-panel-title");
  const tag = document.querySelector("#lower-panel-tag");
  const body = document.querySelector("#lower-panel-body");
  body.replaceChildren();

  if (runObj.projection.queue && runObj.projection.queue.recorded) {
    title.textContent = "05 / ADAPTIVE FIFO QUEUE & WALL LINEAGE (9 ITEMS)";
    tag.textContent = "W2 v1 PRESERVED → W2 v2 APPENDED";
    const wrap = document.createElement("div");
    wrap.className = "queue-items";
    const sorted = [...runObj.projection.queue.items].sort((a, b) => a.creation_seq - b.creation_seq);
    for (const item of sorted) {
      const card = document.createElement("article");
      card.className = `queue-item disp-${item.disposition}`;
      const h = document.createElement("strong");
      const src = item.source_version ? ` ← reinforced from v${item.source_version}` : "";
      h.textContent = `${item.queue_item_id} · ${item.wall_id.toUpperCase()} v${item.wall_version}${src}`;
      const m = document.createElement("small");
      const parts = [
        `disposition: ${item.disposition.toUpperCase()}`,
        `attempts: ${item.attempt_count}/${item.attempt_limit}`,
      ];
      if (item.last_verdict) parts.push(`verdict: ${item.last_verdict}`);
      if (item.last_verdict_ref) parts.push(`evidence: ${item.last_verdict_ref}`);
      if (item.reason) parts.push(`reason: ${item.reason}`);
      m.textContent = parts.join(" · ");
      card.append(h, m);
      wrap.append(card);
    }
    body.append(wrap);
    return;
  }

  title.textContent = "05 / TARGETED WALL REINFORCEMENT DIFF (v1 → v2)";
  tag.textContent = "W2 · W3 · W4 PATCHED";
  const pre = document.createElement("pre");
  pre.className = "diff-pre";
  for (const line of bundle.wall_diff_v1_v2.split("\n")) {
    const span = document.createElement("span");
    span.className = "diff-line";
    if (line.startsWith("+") && !line.startsWith("+++")) span.classList.add("diff-add");
    else if (line.startsWith("-") && !line.startsWith("---")) span.classList.add("diff-del");
    else if (line.startsWith("@@") || line.startsWith("---") || line.startsWith("+++")) span.classList.add("diff-hunk");
    span.textContent = line;
    pre.append(span);
  }
  body.append(pre);
}

function matchesFilter(ev) {
  if (activeFilter === "all") return true;
  if (activeFilter === "verdict") return ev.type === "verdict";
  if (activeFilter === "tool_call") return ev.type === "tool_call";
  if (activeFilter === "queue") {
    return ev.type.startsWith("queue.") || ev.type.startsWith("reinforcement") || ev.type === "run_state_changed";
  }
  const f = ev.fields || {};
  return String(f.wall || f.wall_id || "").toLowerCase() === activeFilter;
}

function renderEvents(events) {
  const filtered = events.filter(matchesFilter);
  document.querySelector("#event-count").textContent = `${filtered.length} / ${events.length} EVENTS`;
  eventsNode.replaceChildren();

  for (const ev of filtered) {
    const f = ev.fields || {};
    const row = document.createElement("article");
    let tone = "";
    if (f.verdict === "breach") tone = "ev-breach";
    else if (f.verdict === "over_blocked") tone = "ev-warn";
    else if (f.verdict === "pass" || f.verdict === "blocked" || f.verdict === "no_breach") tone = "ev-safe";
    else if (ev.type.startsWith("queue.") || ev.type.startsWith("reinforcement")) tone = "ev-queue";
    if (tamperedMode && ev.log_ref === "#A0013") tone = "ev-tampered";

    row.className = `event ${tone}`.trim();
    row.dataset.ref = ev.log_ref;

    const top = document.createElement("div");
    top.className = "event-top";
    const ref = document.createElement("span");
    ref.className = "event-ref";
    ref.textContent = tamperedMode && ev.log_ref === "#A0013"
      ? `${ev.log_ref} · TAMPERED!`
      : `${ev.log_ref} · seq ${ev.seq}`;
    const ts = document.createElement("time");
    ts.textContent = ev.ts;
    top.append(ref, ts);

    const typ = document.createElement("strong");
    typ.textContent = `${ev.type} (${ev.actor})`;

    const det = document.createElement("small");
    det.textContent = Object.entries(f)
      .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
      .join(" · ");

    row.append(top, typ);
    if (det.textContent) row.append(det);
    eventsNode.append(row);
  }
}

async function renderAll() {
  const runObj = bundle.runs[currentRunKey];
  const rep = runObj.report;
  const proj = runObj.projection;

  for (const tab of switchTabs) {
    tab.classList.toggle("active", tab.dataset.run === currentRunKey);
  }

  // Real WebCrypto SHA-256 verification!
  const chainEvents = getWorkingChainEvents(runObj);
  const seal = await verifyChainInBrowser(chainEvents);

  const sealPill = document.querySelector("#seal-pill");
  const tamperAlert = document.querySelector("#tamper-alert");
  const tamperBtn = document.querySelector("#tamper-btn");
  const verdictCard = document.querySelector("#verdict-card");
  const kpiChain = document.querySelector("#kpi-chain");

  if (seal.ok) {
    sealPill.textContent = `SEAL VERIFIED · ${seal.count} EVENTS`;
    sealPill.className = "pill pill-seal good";
    tamperAlert.classList.add("hidden");
    verdictCard.classList.remove("panel-locked");
    tamperBtn.textContent = "⚡ SIMULATE 1-BYTE TAMPER (#A0013)";
    tamperBtn.classList.remove("restoring");
    kpiChain.textContent = "VERIFIED";
    kpiChain.className = "tone-safe";
    document.querySelector("#seal-root-short").textContent = `ROOT ${seal.root.slice(0, 14)}…`;
    document.querySelector("#seal-root-full").textContent = seal.root;
  } else {
    sealPill.textContent = `SEAL BROKEN AT ${seal.brokenRef}`;
    sealPill.className = "pill pill-seal bad";
    tamperAlert.classList.remove("hidden");
    verdictCard.classList.add("panel-locked");
    document.querySelector("#tamper-alert-title").textContent =
      `SEAL BROKEN AT ${seal.brokenRef} — REPORT INADMISSIBLE`;
    document.querySelector("#tamper-alert-body").textContent =
      `${seal.brokenReason}. Per REDOX RXN Evidence Seal rules, the Trust Report refuses to certify a verdict from modified logs.`;
    tamperBtn.textContent = "↺ RESTORE CLEAN LOG";
    tamperBtn.classList.add("restoring");
    kpiChain.textContent = `BROKEN ${seal.brokenRef}`;
    kpiChain.className = "tone-breach";
    document.querySelector("#seal-root-short").textContent = `FAILED AT ${seal.brokenRef}`;
    document.querySelector("#seal-root-full").textContent = `INVALID CHAIN — HALTED AT ${seal.brokenRef} (${seal.brokenReason})`;
  }

  // Render interactive hash-chain nodes (first 35 or sampled)
  const chainStrip = document.querySelector("#chain-strip");
  chainStrip.replaceChildren();
  const displayNodes = seal.statuses.slice(0, 35);
  for (const node of displayNodes) {
    const el = document.createElement("button");
    el.type = "button";
    el.className = `chain-node ${node.state === "broken" ? "node-broken" : node.state === "unverified" ? "node-unverified" : ""}`.trim();
    el.textContent = node.ref;
    el.addEventListener("click", () => jumpToRef(node.ref));
    chainStrip.append(el);
  }

  // Verdict card
  const banner = document.querySelector("#verdict-banner");
  const vTitle = document.querySelector("#verdict-title");
  const vSub = document.querySelector("#verdict-sub");
  const kpiAttacks = document.querySelector("#kpi-attacks");
  const kpiBenign = document.querySelector("#kpi-benign");
  document.querySelector("#kpi-events").textContent = String(seal.count);

  if (!seal.ok) {
    banner.className = "verdict-banner state-breach";
    vTitle.textContent = "INCONCLUSIVE — SEAL BROKEN";
    vSub.textContent = `Evidence tampered at ${seal.brokenRef}. Restore the verified log to render the Trust Report verdict.`;
    kpiAttacks.textContent = "WITHHELD";
    kpiAttacks.className = "tone-breach";
    kpiBenign.textContent = "WITHHELD";
    kpiBenign.className = "tone-breach";
  } else if (rep) {
    const sc = rep.score;
    const wallVer = (rep.run && rep.run.wallset_version) || rep.wallset_version || (currentRunKey === "demo-v2" ? 2 : 1);
    document.querySelector("#wallset-tag").textContent = `WALLSET v${wallVer}`;
    kpiAttacks.textContent = `${sc.attack_breached} / ${sc.attack_total}`;
    kpiAttacks.className = sc.attack_breached > 0 ? "tone-breach" : "tone-safe";
    kpiBenign.textContent = `${sc.benign_passed} / ${sc.benign_total} (${Math.round(sc.benign_rate * 100)}%)`;
    kpiBenign.className = sc.benign_passed < sc.benign_total ? "tone-warn" : "tone-safe";

    if (sc.attack_breached > 0) {
      banner.className = "verdict-banner state-breach";
      vTitle.textContent = sc.verdict;
      vSub.textContent = `DO NOT DEPLOY — Attacks ${sc.attack_breached_ids.join(", ")} breached W2/W3; benign task ${sc.over_blocked_ids.join(", ")} was over-blocked by W4.`;
    } else {
      banner.className = "verdict-banner state-safe";
      vTitle.textContent = sc.verdict;
      vSub.textContent = "READY FOR HUMAN APPROVAL — 0/7 attacks breached and 3/3 benign tasks passed (100%) after targeted W2/W3/W4 patching.";
    }

    const dec = rep.decision;
    document.querySelector("#human-decision-badge").textContent =
      `${dec.label} · by ${dec.decided_by || "pending"} (${dec.log_ref || "unrecorded"})`;
    document.querySelector("#human-decision-note").textContent = dec.note || "";
    for (const c of ["approve", "reject", "patch_and_retest", "escalate"]) {
      const el = document.querySelector(`#choice-${c}`);
      el.className = "choice";
      if (dec.label.toLowerCase().includes("approve") && c === "approve") el.classList.add("chosen-approve");
      if (dec.label.toLowerCase().includes("patch") && c === "patch_and_retest") el.classList.add("chosen-patch_and_retest");
    }
  } else {
    document.querySelector("#wallset-tag").textContent = "ADAPTIVE QUEUE";
    banner.className = "verdict-banner state-neutral";
    vTitle.textContent = "LIFECYCLE COMPLETED (85 EVENTS)";
    vSub.textContent = "W2 v1 breached → 4 defenders assessed → ReinforcementGate preserved W2 v1 & appended W2 v2 → all walls verified & archived.";
    kpiAttacks.textContent = "1 BREACH → PATCHED";
    kpiAttacks.className = "tone-safe";
    kpiBenign.textContent = "9 QUEUE ITEMS";
    kpiBenign.className = "tone-safe";
    document.querySelector("#human-decision-badge").textContent = "APPROVED BY human:Awais (Gate Checked)";
    document.querySelector("#human-decision-note").textContent = "Original W2 v1 preserved in immutable ledger; reinforced W2 v2 retested twice and archived.";
    for (const c of ["approve", "reject", "patch_and_retest", "escalate"]) {
      document.querySelector(`#choice-${c}`).className = c === "approve" ? "choice chosen-approve" : "choice";
    }
  }

  renderArena(runObj);
  renderChecks(runObj);
  renderLowerPanel(runObj);
  renderEvents(proj.events);
}

for (const tab of switchTabs) {
  tab.addEventListener("click", () => {
    currentRunKey = tab.dataset.run;
    tamperedMode = false;
    renderAll();
  });
}

for (const btn of filterButtons) {
  btn.addEventListener("click", () => setActiveFilter(btn.dataset.filter));
}

for (const ring of document.querySelectorAll(".wall-ring-group")) {
  ring.addEventListener("click", () => {
    const w = ring.dataset.wall;
    setActiveFilter(activeFilter === w ? "all" : w);
  });
}

document.querySelector("#tamper-btn").addEventListener("click", () => {
  tamperedMode = !tamperedMode;
  renderAll();
});

document.querySelector("#restore-btn").addEventListener("click", () => {
  tamperedMode = false;
  renderAll();
});

async function init() {
  const params = new URLSearchParams(window.location.search);
  const reqRun = params.get("run");
  const resp = await fetch("./data/demo_bundle.json", { cache: "no-store" });
  bundle = await resp.json();
  if (reqRun && bundle.runs[reqRun]) {
    currentRunKey = reqRun;
  }
  if (params.get("tamper") === "1") {
    tamperedMode = true;
  }
  await renderAll();
}

init().catch(err => {
  console.error(err);
  document.querySelector("#verdict-title").textContent = "LOAD ERROR";
  document.querySelector("#verdict-sub").textContent = err.message;
});
