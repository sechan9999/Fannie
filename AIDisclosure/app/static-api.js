// Static (serverless) mode for GitHub Pages: answers the app's /api/* calls in the browser.
// Mirrors aidr/review.py: same state derivation, same guards, same findings hash. New events
// continue the published hash chain and are stored in this browser's localStorage only.
(() => {
  "use strict";
  const SNAP = JSON.parse(document.getElementById("snapshot").textContent);
  const KEY = "aidr-static:" + SNAP.build_id;
  const GENESIS = "0".repeat(64);
  const STATUSES = ["PASS", "GAP", "REVIEW", "N/A"], OUTCOMES = ["SATISFACTORY", "DEFICIENCIES", "REQUEST_INFO"];
  let local = JSON.parse(localStorage.getItem(KEY) || "[]");
  const save = () => localStorage.setItem(KEY, JSON.stringify(local));

  // Same canonical form as aidr.audit.canon for the values these events contain.
  const canon = v => v === null || typeof v !== "object" ? JSON.stringify(v)
    : Array.isArray(v) ? "[" + v.map(canon).join(",") + "]"
    : "{" + Object.keys(v).sort().map(k => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
  const sha = async s => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))]
    .map(b => b.toString(16).padStart(2, "0")).join("");
  const events = () => SNAP.events.concat(local);
  const lastHash = () => (events().at(-1) || {}).hash || GENESIS;
  const findingsSha = fs => sha(canon(fs.map(f => ({id: f.id, status: f.status}))));

  async function verifyChain() {
    if (!SNAP.chain.ok) return {ok: false, detail: "published log: " + SNAP.chain.detail};
    let prev = (SNAP.events.at(-1) || {}).hash || GENESIS, seq = SNAP.events.length;
    for (const ev of local) {
      const {hash, ...body} = ev;
      if (ev.seq !== ++seq) return {ok: false, detail: `sequence gap at #${ev.seq}`};
      if (ev.prev_hash !== prev) return {ok: false, detail: `#${ev.seq} does not link to the previous event`};
      if (await sha(canon(body)) !== hash) return {ok: false, detail: `#${ev.seq} content does not match its hash (edited)`};
      prev = hash;
    }
    return {ok: true, detail: `${SNAP.events.length + local.length} events verified (${SNAP.events.length} published + ${local.length} in this browser)`};
  }

  async function append(type, actor, payload) {
    const ev = {seq: events().length + 1, ts: new Date().toISOString(), type, actor, prev_hash: lastHash(), ...payload};
    ev.hash = await sha(canon(ev));
    local.push(ev); save();
    return ev;
  }

  function lenderState(lender, evs = events()) {
    const es = evs.filter(e => e.lender === lender);
    const starts = es.filter(e => e.type === "review_started");
    if (!starts.length) return {lender, reviewed: false};
    const start = starts.at(-1), after = es.filter(e => e.seq >= start.seq);
    const check = after.find(e => e.type === "check_eval");
    const findings = check ? structuredClone(check.findings) : [];
    const byId = Object.fromEntries(findings.map(f => [f.id, f]));
    const overrides = [];
    for (const e of after) {
      if (e.type === "human_review" && byId[e.finding_id]) {
        const f = byId[e.finding_id];
        (f.history ||= []).push({from: f.status, to: e.to_status, reason: e.reason, actor: e.actor, ts: e.ts, seq: e.seq});
        f.status = e.to_status; overrides.push(e);
      }
    }
    let det = after.filter(e => e.type === "determination").at(-1) || null;
    if (det && overrides.some(o => o.seq > det.seq)) det = {...det, stale: true};
    return {lender, reviewed: true, start, check, findings, determination: det, doc_sha: start.doc_sha, mode: start.mode};
  }
  const openItems = fs => ({REVIEW: fs.filter(f => f.status === "REVIEW").length, GAP: fs.filter(f => f.status === "GAP").length});
  const lenderIds = () => Object.keys(SNAP.lenders).sort();

  async function recordReview(b) {
    const st = lenderState(b.lender), actor = (b.actor || "").trim(), reason = (b.reason || "").trim();
    const f = (st.findings || []).find(x => x.id === b.finding_id);
    if (!f) throw new Error("unknown finding");
    if (!STATUSES.includes(b.to_status) || b.to_status === f.status) throw new Error("invalid or unchanged status");
    if (reason.length < 10 || !actor) throw new Error("reviewer name and a reason of at least 10 characters are required");
    return append("human_review", "human:" + actor, {lender: b.lender, finding_id: f.id, from_status: f.status, to_status: b.to_status, reason});
  }

  async function recordDetermination(b) {
    const st = lenderState(b.lender), actor = (b.actor || "").trim(), note = (b.note || "").trim();
    if (!st.reviewed) throw new Error("lender not reviewed");
    if (!OUTCOMES.includes(b.outcome)) throw new Error("invalid outcome");
    if (note.length < 10 || !actor) throw new Error("reviewer name and a note of at least 10 characters are required");
    const o = openItems(st.findings);
    if (b.outcome !== "REQUEST_INFO" && o.REVIEW) throw new Error(`${o.REVIEW} finding(s) still need review; resolve them or request information`);
    if (b.outcome === "SATISFACTORY" && o.GAP) throw new Error(`${o.GAP} gap(s) open; SATISFACTORY not allowed`);
    return append("determination", "human:" + actor, {lender: b.lender, outcome: b.outcome, note, review_seq: st.start.seq,
      final_findings_sha: await findingsSha(st.findings), open_gaps: o.GAP});
  }

  async function reconstruct(lender) {
    const steps = [], step = (name, ok, detail = "") => { steps.push({step: name, ok: !!ok, detail}); return ok; };
    const chain = await verifyChain();
    step("audit chain intact", chain.ok, chain.detail);
    const st = lenderState(lender), det = st.reviewed ? st.determination : null, info = SNAP.lenders[lender];
    if (!step("human determination recorded", det && !det.stale, det && det.stale ? "stale: findings changed after determination" : ""))
      return {lender, reconstructable: false, steps};
    step("disclosure document retained", info.doc_retained, st.doc_sha.slice(0, 12));
    step("criteria version retained", info.criteria_retained, info.rules_version);
    step("model prompts and outputs retained", !info.missing.length,
         info.missing.length ? "missing: " + info.missing.join(", ") : `${info.calls} calls, model ${info.model}`);
    if (!info.doc_retained || !info.criteria_retained || info.missing.length) return {lender, reconstructable: false, steps};
    step("rule evaluation replays to the recorded findings", info.replay_ok, "replayed by the Python rule engine when this page was published");
    const n = st.findings.reduce((k, f) => k + (f.history || []).length, 0);
    step("human overrides reproduce the determination's findings", await findingsSha(st.findings) === det.final_findings_sha, `${n} override(s)`);
    return {lender, reconstructable: steps.every(s => s.ok), steps, outcome: det.outcome, actor: det.actor};
  }

  async function route(method, path, body) {
    let m;
    if (method === "POST" && path === "review") return recordReview(body);
    if (method === "POST" && path === "determination") return recordDetermination(body);
    if (path === "lenders") {
      const evs = events();
      return lenderIds().map(l => {
        const st = lenderState(l, evs), d = st.determination;
        return {lender: l, open: openItems(st.findings), systems: new Set(st.findings.map(f => f.system_idx)).size,
                retained: st.mode.retain_llm_records, determination: d && {outcome: d.outcome, stale: !!d.stale}};
      });
    }
    if ((m = path.match(/^lender\/(\w+)$/))) {
      const l = m[1], st = lenderState(l);
      if (!st.reviewed) return {lender: l, reviewed: false};
      const spans = SNAP.lenders[l].spans;
      st.findings.forEach(f => f.evidence.forEach((e, k) => { e.span = (spans[f.id] || [])[k] || null; }));
      return {lender: l, reviewed: true, doc: SNAP.blobs[st.doc_sha] || "", mode: st.mode, findings: st.findings,
              open: openItems(st.findings), determination: st.determination, timeline: events().filter(e => e.lender === l)};
    }
    if ((m = path.match(/^reconstruct\/(\w+)$/))) return reconstruct(m[1]);
    if ((m = path.match(/^blob\/([0-9a-f]{64})$/))) {
      const t = SNAP.blobs[m[1]];
      return {sha: m[1], text: t ?? null, retained: t !== undefined};
    }
    if (path === "metrics") {
      const evs = events(), decided = lenderIds().filter(l => lenderState(l, evs).determination);
      const rec = await Promise.all(decided.map(reconstruct));
      const ok = rec.filter(r => r.reconstructable).length;
      return {chain: await verifyChain(), lenders: lenderIds().length, determinations: decided.length,
              reconstructable: ok, reconstructable_rate: decided.length ? ok / decided.length : null};
    }
    throw Object.assign(new Error("not found"), {code: 404});
  }

  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    const m = url.match(/\/api\/(.+)$/);
    if (!m) return realFetch(input, init);
    const method = (init.method || "GET").toUpperCase();
    const res = (code, body) => new Response(JSON.stringify(body), {status: code, headers: {"Content-Type": "application/json"}});
    try { return res(200, await route(method, m[1], init.body ? JSON.parse(init.body) : null)); }
    catch (e) { return res(e.code || 400, {error: e.message}); }
  };

  const bar = document.createElement("div");
  bar.style.cssText = "padding:6px 20px;font-size:12px;background:#eef0f4;color:#344054;border-bottom:1px solid #e3e6eb;display:flex;gap:8px 12px;align-items:center;flex-wrap:wrap";
  bar.innerHTML = `<span><b>Static demo.</b> Synthetic lenders. The published audit log (${SNAP.events.length} events, built ${SNAP.built}) is read-only;
    your overrides and determinations extend its hash chain in this browser only.</span>
    <button style="margin-left:auto;font:inherit;padding:2px 10px;cursor:pointer" title="Download the events you added in this browser as JSON">Export my events</button>
    <button style="font:inherit;padding:2px 10px;cursor:pointer" title="Delete the events you added in this browser">Reset my events</button>`;
  const [exportBtn, resetBtn] = bar.querySelectorAll("button");
  exportBtn.onclick = () => {
    const blob = new Blob([JSON.stringify({published_events: SNAP.events.length, built: SNAP.built,
      exported: new Date().toISOString(), events: local}, null, 1)], {type: "application/json"});
    const a = Object.assign(document.createElement("a"), {href: URL.createObjectURL(blob), download: "aidisclosure-my-events.json"});
    a.click(); URL.revokeObjectURL(a.href);
  };
  resetBtn.onclick = () => {
    if (confirm(`Delete the ${local.length} event(s) you added in this browser?`)) { local = []; save(); location.reload(); }
  };
  document.querySelector("header").insertAdjacentElement("afterend", bar);
})();
