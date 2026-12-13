// Builds the finals talk as a PowerPoint file: Final_delivery/6_presentation/KYA_finals_talk.pptx
//
// Why a generator: every number on the slides is typed once, here, next to where it
// came from (results/evaluation/test/metrics.json, results/latency/latency.json,
// Final_delivery/2_results_summary, results/v2_retrained/REPORT.md), so a rebuild
// can't drift from the results. Edit the .pptx by hand for wording; rebuild only if
// the numbers change.
//
// Rebuild:  npm install pptxgenjs react-icons react react-dom sharp   (in any folder)
//           NODE_PATH=<that folder>/node_modules node docs/talk/pptx/build_deck.js <out.pptx>
//           Optional: PPTX_APPLY_THEME=<path to apply_theme.js> writes the palette into the theme.

const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const lu = require("react-icons/lu");

const OUT = process.argv[2] || path.join(__dirname, "KYA_finals_talk.pptx");

// The bank's own palette (jade and brass on deep ink), so the talk and the demo look like one product.
const HEX = {
  ink: "10262A", ink2: "1B3A3F", paper: "F5F6F1", white: "FFFFFF",
  jade: "2E8B74", jadeD: "1F6E5B", jadeL: "5FC2A6", jadeTint: "E3F0EA",
  brass: "C59A3D", brassD: "7A5A14", brassTint: "F4ECDA",
  red: "B3412F", redTint: "F7E4E0", amber: "9A5B1E", amberTint: "F3E6DA",
  muted: "4A5A5C", mutedL: "B9CCC8", line: "CBD3CC", border: "E1E6E0", grey: "9AA8A6",
};

const THEME = {
  name: "KYA Jade and Brass",
  headFontFace: "Georgia",
  bodyFontFace: "Segoe UI",
  colors: {
    dk1: HEX.ink, lt1: HEX.white, dk2: HEX.ink2, lt2: HEX.paper,
    accent1: HEX.jadeD, accent2: HEX.brass, accent3: HEX.red,
    accent4: HEX.jade, accent5: HEX.brassD, accent6: HEX.amber,
    hlink: HEX.jadeD, folHlink: HEX.brassD,
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "Team KYA";
pres.title = "KYA: Know Your Agent (finals talk)";
pres.subject = "Perfios x Techfest IIT Bombay 2026, Problem 2";

const C = pres.SchemeColor;
const K = {
  ink: C.text1, ink2: C.text2, white: C.background1, paper: C.background2,
  jadeD: C.accent1, brass: C.accent2, red: C.accent3, jade: C.accent4, brassD: C.accent5, amber: C.accent6,
};
const HEAD = "+mj-lt"; // the theme's heading font (Georgia)
const MONO = "Consolas";
const ACTION_COLOR = { allow: K.jadeD, step_up: K.brassD, hold: K.amber, block: K.red };

// ---------- layouts ----------
function contentLayout(name, dark) {
  pres.defineSlideMaster({
    title: name,
    background: { color: dark ? K.ink : K.paper },
    objects: [
      { placeholder: { options: { name: "eyebrow", type: "body", x: 0.6, y: 0.42, w: 12.13, h: 0.32, fontFace: MONO, fontSize: 12, bold: true, color: dark ? K.brass : K.jadeD, charSpacing: 1.5, margin: 0, valign: "top" }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.76, w: 12.13, h: 0.8, fontSize: 32, bold: true, color: dark ? K.white : K.ink, margin: 0, valign: "top", align: "left" }, text: "" } },
      { text: { text: "KYA · Know Your Agent", options: { x: 0.6, y: 7.02, w: 5, h: 0.28, fontSize: 10, color: dark ? HEX.mutedL : HEX.muted, margin: 0 } } },
    ],
    slideNumber: { x: 12.13, y: 7.02, w: 0.6, h: 0.28, fontSize: 10, color: dark ? HEX.mutedL : HEX.muted, align: "right" },
  });
}
contentLayout("KYA_CONTENT", false);
contentLayout("KYA_CONTENT_DARK", true);
pres.defineSlideMaster({ title: "KYA_COVER", background: { color: K.ink }, objects: [] });

// ---------- helpers ----------
async function iconData(name, hexColor, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(lu[name], { color: "#" + hexColor, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

function shadow() {
  return { type: "outer", color: HEX.ink, opacity: 0.08, blur: 10, offset: 2, angle: 90 };
}

function card(slide, x, y, w, h, opt = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: opt.radius ?? 0.12,
    fill: { color: opt.fill || K.white },
    line: opt.lineHex ? { color: opt.lineHex, width: 0.75 } : opt.fill ? { type: "none" } : { color: HEX.border, width: 0.75 },
    shadow: opt.flat ? undefined : shadow(),
    objectName: opt.name,
  });
}

function text(slide, t, x, y, w, h, opt = {}) {
  slide.addText(t, { x, y, w, h, isTextBox: true, margin: 0, valign: "top", fontSize: 14, color: K.ink, ...opt });
}

function pill(slide, label, x, y, w = 1.0, h = 0.34, fs = 12) {
  slide.addText(label, {
    shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: h / 2, x, y, w, h,
    fill: { color: ACTION_COLOR[label] }, color: K.white, fontFace: MONO, fontSize: fs, bold: true,
    align: "center", valign: "middle", margin: 0, objectName: "pill " + label,
  });
}

async function iconCircle(slide, name, x, y, d, fillColor, iconHex) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fillColor }, line: { type: "none" } });
  const pad = d * 0.24;
  slide.addImage({ data: await iconData(name, iconHex), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad, altText: "" });
}

async function icon(slide, name, x, y, d, iconHex) {
  slide.addImage({ data: await iconData(name, iconHex), x, y, w: d, h: d, altText: "" });
}

function arrow(slide, x1, y1, x2, y2, opt = {}) {
  slide.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1,
    line: { color: opt.color || K.jade, width: opt.width || 1.75, endArrowType: "triangle", beginArrowType: opt.both ? "triangle" : undefined },
  });
}

function stat(slide, value, label, x, y, w, opt = {}) {
  const size = opt.size || 48;
  const vh = size / 72 * 1.2;
  text(slide, value, x, y, w, vh, { fontSize: size, bold: true, color: opt.color || K.ink, valign: "bottom" });
  text(slide, label, x, y + vh + 0.04, w, opt.labelH || 0.5, { fontSize: opt.labelSize || 13, color: opt.labelColor || HEX.muted });
}

// A table row style: hairlines between rows only, no boxes.
const HAIR = { type: "solid", pt: 0.75, color: HEX.line };
const NONE = { type: "none" };
function th(t, opt = {}) {
  return { text: t, options: { bold: true, color: HEX.muted, fontSize: opt.fontSize || 12, border: [NONE, NONE, { type: "solid", pt: 1.5, color: HEX.ink }, NONE], align: opt.align || "left", valign: "bottom", ...opt } };
}
function td(t, opt = {}) {
  return { text: t, options: { color: K.ink, border: [NONE, NONE, HAIR, NONE], valign: "middle", ...opt } };
}

function slideOf(master, section) {
  return pres.addSlide({ masterName: master, sectionTitle: section });
}
function heading(slide, eyebrow, title) {
  slide.addText(eyebrow, { placeholder: "eyebrow" });
  slide.addText(title, { placeholder: "title" });
}

const S1 = "Problem and approach";
const S2 = "Live demo";
const S3 = "Results";
const S4 = "Limitations and next steps";
const S5 = "Backup for Q&A";

async function build() {
  // ===================================================== 1 · cover
  pres.addSection({ title: S1 });
  {
    const s = slideOf("KYA_COVER", S1);
    text(s, "PERFIOS × TECHFEST IIT BOMBAY · PROBLEM 2 · FINALS, DECEMBER 2026", 0.7, 0.6, 9.5, 0.32, { fontFace: MONO, fontSize: 12, bold: true, color: K.brass, charSpacing: 1.5 });
    text(s, "KYA", 0.7, 1.35, 6, 1.35, { fontFace: HEAD, fontSize: 88, bold: true, color: K.white, valign: "bottom" });
    text(s, "Know Your Agent", 0.7, 2.75, 7.4, 0.7, { fontFace: HEAD, fontSize: 36, color: HEX.jadeL });
    text(s, "Real-time detection and trust scoring for AI agents in banking sessions: who is driving, whether they may, and whose instructions they follow.", 0.7, 3.6, 7.3, 1.2, { fontSize: 18, color: HEX.mutedL });
    stat(s, "5.6 ms", "p95 decision time, laptop CPU", 0.7, 5.05, 2.5, { size: 34, color: HEX.jadeL, labelColor: HEX.mutedL, labelSize: 12 });
    stat(s, "100%", "decisions with ranked reasons", 3.35, 5.05, 2.5, { size: 34, color: K.white, labelColor: HEX.mutedL, labelSize: 12 });
    stat(s, "0", "LLM or network calls in the scorer", 6.0, 5.05, 2.6, { size: 34, color: K.brass, labelColor: HEX.mutedL, labelSize: 12 });

    // A real decision, so the first thing the judges see is the product's output.
    card(s, 8.75, 1.35, 3.95, 4.95, { fill: K.ink2, flat: true, name: "decision card" });
    text(s, "A REAL DECISION · DEMO SCENE 3", 9.05, 1.6, 3.5, 0.3, { fontFace: MONO, fontSize: 11, bold: true, color: K.brass });
    const rows = [["agent_class", "llm_agent"], ["agent_trust_score", "49 / 100"]];
    rows.forEach(([k, v], i) => {
      text(s, k, 9.05, 2.1 + i * 0.85, 3.4, 0.25, { fontFace: MONO, fontSize: 11, color: HEX.mutedL });
      text(s, v, 9.05, 2.35 + i * 0.85, 3.4, 0.4, { fontFace: MONO, fontSize: 20, bold: true, color: K.white });
    });
    text(s, "action", 9.05, 3.8, 3.4, 0.25, { fontFace: MONO, fontSize: 11, color: HEX.mutedL });
    pill(s, "block", 9.05, 4.1, 1.3, 0.4, 15);
    text(s, "top reason", 9.05, 4.75, 3.4, 0.25, { fontFace: MONO, fontSize: 11, color: HEX.mutedL });
    text(s, "The customer's mandate permits bill payments only", 9.05, 5.0, 3.4, 0.6, { fontSize: 14, color: K.white });
    text(s, "decided in 4.9 ms", 9.05, 5.75, 3.4, 0.3, { fontFace: MONO, fontSize: 11, color: HEX.mutedL });

    s.addNotes(`0:00–0:30 (30 s)
Good morning. We are team KYA: Know Your Agent.
KYA reads one banking session as it happens and decides, in a few milliseconds, whether a person, a script or an AI agent is driving, whether that driver is allowed to do what it is doing, and whose instructions it is really following.
The card on the right is a real decision from our demo: a genuine, signed AI agent, blocked in under 5 milliseconds, with the reason in plain words.
The three numbers at the bottom are the promises we will prove: under six milliseconds at the 95th percentile, a reason on every decision, and a scorer with no LLM or network call, so it cannot be prompt-injected.`);
  }

  // ===================================================== 2 · problem
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "THE PROBLEM", "Banks see the payment, not who made it or why");
    const cards = [
      { icon: "LuMessageSquareWarning", tint: HEX.redTint, ih: HEX.red, pill: "hijacked", pc: "block", pw: 1.15, h: "A genuine agent, someone else's orders", b: "The customer's own signed agent reads a fake bill or a planted note and pays the attacker. Every credential checks out." },
      { icon: "LuVenetianMask", tint: HEX.amberTint, ih: HEX.amber, pill: "impostor", pc: "hold", pw: 1.15, h: "An agent that isn't who it says", b: "A stolen mandate, a forged signature or a revoked key, presented by software that looks just like the real one." },
      { icon: "LuZap", tint: HEX.brassTint, ih: HEX.brassD, pill: "old fraud, faster", pc: "step_up", pw: 1.85, h: "Bots at machine speed", b: "Credential stuffing, balance scraping, mule forwarding and sign-up farms, now cheap to run at scale." },
    ];
    for (let i = 0; i < 3; i++) {
      const c = cards[i];
      const x = 0.6 + i * 4.19;
      card(s, x, 1.85, 3.75, 3.75, { name: "problem card " + (i + 1) });
      await iconCircle(s, c.icon, x + 0.35, 2.2, 0.72, c.tint, c.ih);
      s.addText(c.pill, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.17, x: x + 1.3, y: 2.39, w: c.pw, h: 0.34, fill: { color: ACTION_COLOR[c.pc] }, color: K.white, fontFace: MONO, fontSize: 12, bold: true, align: "center", valign: "middle", margin: 0 });
      text(s, c.h, x + 0.35, 3.15, 3.05, 0.8, { fontFace: HEAD, fontSize: 18, bold: true });
      text(s, c.b, x + 0.35, 4.0, 3.05, 1.45, { fontSize: 14, color: HEX.muted });
    }
    card(s, 0.6, 5.95, 12.13, 0.7, { fill: HEX.jadeTint, flat: true, radius: 0.1, name: "punchline" });
    text(s, "A rule on the amount alone can't tell any of these apart from a customer paying their own bill.", 0.9, 5.95, 11.6, 0.7, { fontSize: 17, bold: true, valign: "middle" });
    s.addNotes(`0:30–1:30 (60 s)
Customers are starting to hand payments to AI agents: pay my electricity bill, pay this invoice. That creates three problems a bank cannot see today.
First, the hijack: the agent is the customer's own, properly signed, but it reads a fake bill or a planted instruction and pays the attacker. Every credential is genuine, so identity checks pass.
Second, the impostor: software presenting a stolen mandate, a forged signature or a revoked key.
Third, the old fraud we already know: credential stuffing, scraping, mule accounts and fake sign-ups, now cheaper and faster with automation.
The point of this slide: a bank rule looks at the payment, the amount and maybe whether the payee is new. It cannot see who was driving the session, whether that driver was allowed, or whose instructions it followed. That is the gap KYA fills.`);
  }

  // ===================================================== 3 · output
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "WHAT KYA RETURNS", "Five fields per session, before the money moves");
    const rows = [
      [th("Field"), th("Demo scene 3 (a hijacked, signed agent)")],
      [td("agent_class", { fontFace: MONO }), td("llm_agent", { fontFace: MONO })],
      [td("agent_trust_score", { fontFace: MONO }), td("49 / 100", { fontFace: MONO, bold: true })],
      [td("action", { fontFace: MONO }), td("block", { fontFace: MONO, bold: true, color: K.red })],
      [td("reason_codes", { fontFace: MONO }), td("ranked, plain language, at least 3")],
      [td("scoring_latency_ms", { fontFace: MONO }), td("4.9", { fontFace: MONO })],
    ];
    s.addTable(rows, { x: 0.6, y: 1.95, w: 6.8, colW: [2.9, 3.9], rowH: 0.58, fontSize: 15, margin: [0.03, 0.1, 0.03, 0.06] });
    text(s, "The brief's contract. Everything else (p_fraud, lane scores, the evidence ledger, each action's cost, a counterfactual) is in a details block an analyst can open.", 0.6, 5.7, 6.8, 0.9, { fontSize: 13, color: HEX.muted });

    card(s, 7.85, 1.95, 4.88, 2.35, { name: "trust score card" });
    text(s, "Trust score", 8.15, 2.15, 4.3, 0.4, { fontFace: HEAD, fontSize: 18, bold: true });
    text(s, "50 + 5·log₂((1−p)/p), clamped to 0–100", 8.15, 2.6, 4.3, 0.32, { fontFace: MONO, fontSize: 13, color: K.jadeD });
    text(s, "Every 5 points doubles the odds that the action is legitimate.", 8.15, 2.95, 4.3, 0.5, { fontSize: 13, color: HEX.muted });
    // A small scale with three real decisions on it.
    const sx = 8.25, sw = 4.1, sy = 3.62;
    s.addShape(pres.shapes.LINE, { x: sx, y: sy, w: sw, h: 0, line: { color: HEX.line, width: 2.5 } });
    text(s, "0", sx - 0.15, sy + 0.08, 0.3, 0.22, { fontSize: 10, color: HEX.muted, align: "center" });
    text(s, "100", sx + sw - 0.2, sy + 0.08, 0.4, 0.22, { fontSize: 10, color: HEX.muted, align: "center" });
    [[21, K.red, "21 stuffing bot"], [49, K.red, "49 scene 3"], [79, K.jadeD, "79 scene 2"]].forEach(([v, col, lab]) => {
      const cx = sx + (v / 100) * sw;
      s.addShape(pres.shapes.OVAL, { x: cx - 0.08, y: sy - 0.08, w: 0.16, h: 0.16, fill: { color: col }, line: { type: "none" } });
      text(s, lab, cx - 0.6, sy + 0.12, 1.2, 0.22, { fontSize: 10, color: HEX.muted, align: "center" });
    });

    card(s, 7.85, 4.5, 4.88, 2.1, { name: "four actions card" });
    text(s, "Four actions", 8.15, 4.7, 4.3, 0.4, { fontFace: HEAD, fontSize: 18, bold: true });
    pill(s, "allow", 8.15, 5.2, 0.9); pill(s, "step_up", 9.2, 5.2, 1.1); pill(s, "hold", 10.45, 5.2, 0.8); pill(s, "block", 11.4, 5.2, 0.9);
    text(s, "The cheapest under the brief's cost matrix, then tightened by rule, novelty and degraded floors.", 8.15, 5.7, 4.3, 0.75, { fontSize: 13, color: HEX.muted });
    s.addNotes(`1:30–2:10 (40 s)
This is the brief's contract. For every session KYA returns five fields: agent class, a trust score from 0 to 100, one of four actions, ranked plain-language reasons, and the latency it measured itself.
The left column is a real decision from our demo's third scene: a genuine, signed Claude agent told to pay a fake bill. llm_agent, trust 49, block, 4.9 milliseconds.
The trust score is the log-odds of the fraud probability, so every 5 points doubles the odds the action is legitimate. On the scale: a credential-stuffing bot sits at 21, the hijacked agent at 49, a legitimate agent at 79.
Everything behind it, the probability, lane scores, evidence, costs and a counterfactual, sits in a details block an analyst can open.`);
  }

  // ===================================================== 4 · architecture
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "ARCHITECTURE", "One request per payment, answered in milliseconds");
    const lab = (t, x, y) => text(s, t, x, y, 4.2, 0.28, { fontFace: MONO, fontSize: 11, bold: true, color: K.jadeD, charSpacing: 1 });
    lab("OUTSIDE THE BANK", 0.6, 1.72); lab("MOCK BANK", 3.35, 1.72); lab("KYA SCORER · NO LLM, NO NETWORK", 6.75, 1.72); lab("TO THE BANK", 11.15, 1.72);

    const two = (title, sub, x, y, w, h, opt = {}) => {
      card(s, x, y, w, h, { fill: opt.fill, lineHex: opt.lineHex, flat: opt.flat });
      s.addText([
        { text: title, options: { bold: true, fontSize: opt.ts || 13, color: opt.tc || K.ink, breakLine: true } },
        { text: sub, options: { fontSize: opt.ss || 11, color: opt.sc || HEX.muted } },
      ], { x: x + 0.12, y: y + 0.05, w: w - 0.24, h: h - 0.1, isTextBox: true, margin: 0, valign: "middle" });
    };
    two("Person", "their own hands", 0.6, 2.1, 2.3, 0.52);
    two("Scripted bot", "Selenium, Playwright, HTTP", 0.6, 2.72, 2.3, 0.52);
    two("AI agent", "signed requests + mandate", 0.6, 3.34, 2.3, 0.52);
    two("Attacker site", "fake bills, planted notes", 0.6, 3.96, 2.3, 0.52, { fill: HEX.redTint, lineHex: HEX.red, tc: K.red });
    arrow(s, 2.95, 3.29, 3.3, 3.29);

    two("Gateway", "checks each agent's signature, logs it, never rejects", 3.35, 2.1, 2.6, 0.74);
    two("Telemetry", "6 base + extended event types; key timing only", 3.35, 2.92, 2.6, 0.74);
    two("Write-time jobs", "injection scan, payee name lookup", 3.35, 3.74, 2.6, 0.74);

    arrow(s, 6.0, 3.29, 6.7, 3.29, { both: true });
    text(s, "POST\n/score", 5.95, 2.82, 0.8, 0.42, { fontFace: MONO, fontSize: 10, color: K.jadeD, align: "center", valign: "bottom" });

    card(s, 6.75, 2.1, 3.95, 2.38, { fill: K.ink, flat: true, name: "scorer" });
    const lanes = ["actor", "authenticity", "authority", "allegiance", "context"];
    lanes.forEach((l, i) => {
      const col = i % 3, row = Math.floor(i / 3);
      s.addText(l, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x: 6.89 + col * 1.25, y: 2.25 + row * 0.44, w: 1.17, h: 0.36, fill: { color: K.jade }, color: K.white, fontSize: 11, bold: true, align: "center", valign: "middle", margin: 0 });
    });
    text(s, "5 lanes", 9.39, 2.69, 1.17, 0.36, { fontSize: 11, color: HEX.mutedL, align: "center", valign: "middle" });
    ["↓  evidence ledger: code, points, cited events", "↓  fusion → calibrated p_fraud", "↓  cheapest action, then strictest of 4 floors"].forEach((t, i) => {
      text(s, t, 6.95, 3.25 + i * 0.38, 3.65, 0.34, { fontSize: 12, color: K.white, valign: "middle" });
    });
    arrow(s, 10.75, 3.29, 11.1, 3.29);

    card(s, 11.15, 2.1, 1.58, 2.38, { name: "output" });
    ["agent_class", "trust 0–100", "action", "reasons ≥ 3", "latency ms"].forEach((t, i) => {
      text(s, t, 11.27, 2.25 + i * 0.42, 1.4, 0.32, { fontFace: MONO, fontSize: 11, valign: "middle" });
    });

    // Below: what happens outside the 100 ms path.
    card(s, 0.6, 5.2, 2.3, 1.45, { fill: HEX.jadeTint, flat: true });
    s.addText([
      { text: "Why it holds up", options: { bold: true, fontSize: 13, breakLine: true } },
      { text: "no LLM in the scorer · models only tighten · failures step up · every decision replays", options: { fontSize: 11, color: HEX.muted } },
    ], { x: 0.72, y: 5.27, w: 2.06, h: 1.31, isTextBox: true, margin: 0, valign: "middle", color: K.ink });
    two("POST /observe → updaters", "profile · mandate counters · memory sketches (HyperLogLog, count-min, MinHash) · reputation", 3.35, 5.2, 2.6, 1.45);
    two("State store", "a view as of T shows only writes before T", 6.75, 5.2, 1.85, 1.45);
    two("Models", "actor A · B, novelty, fusion; loaded once, hash-checked", 8.85, 5.2, 1.85, 1.45);
    two("Training", "offline; time-ordered replay; test opened once", 11.15, 5.2, 1.58, 1.45);
    arrow(s, 4.65, 4.52, 4.65, 5.16);
    arrow(s, 6.0, 5.92, 6.71, 5.92);
    arrow(s, 7.675, 5.16, 7.675, 4.52);
    arrow(s, 9.775, 5.16, 9.775, 4.52);
    arrow(s, 11.11, 5.92, 10.74, 5.92);
    s.addNotes(`2:10–3:10 (60 s)  [The whiteboard shows the same picture if a judge wants to dig in.]
Here is the whole system. On the left, who arrives: a person, a scripted bot, or an AI agent that signs every request and carries a mandate signed by the customer. And somewhere outside, an attacker's page.
The mock bank logs every event. Its gateway checks each agent's signature and logs the verdict, but never rejects: the scorer decides. Write-time jobs scan outside text for injected instructions and look up payee names when the bank writes the event, so the scorer only ever sees a flag, never attacker text.
At each payment the bank calls POST /score with the session's events. The scorer runs five lanes, writes every finding into one ledger, turns it into a calibrated fraud probability, and picks an action. The answer goes back in about 5 milliseconds.
Underneath, outside the scoring path: when a visit ends the bank calls /observe, which updates the customer's profile, mandate counters, memory sketches and reputation in a state store. That store is point-in-time: a decision only sees what was true before it. Models are trained offline and loaded once.`);
  }

  // ===================================================== 5 · inside the scorer
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "INSIDE THE SCORER", "Five lanes, one ledger, the strictest of four floors");
    card(s, 0.6, 2.55, 2.2, 2.75, { name: "input" });
    await iconCircle(s, "LuFileText", 0.85, 2.8, 0.62, HEX.jadeTint, HEX.jadeD);
    text(s, "Session log", 0.85, 3.6, 1.8, 0.4, { fontFace: HEAD, fontSize: 17, bold: true });
    text(s, "+ the state store as of the payment: only the past is visible", 0.85, 4.02, 1.8, 1.1, { fontSize: 13, color: HEX.muted });
    arrow(s, 2.85, 3.92, 3.2, 3.92);

    const lanes = [
      ["LuScanFace", "actor", "who is driving?", "behaviour only · 2 LightGBM models · novelty"],
      ["LuKeyRound", "authenticity", "is it the named agent?", "Ed25519 signatures · registry as of that moment"],
      ["LuScrollText", "authority", "is it inside the signed mandate?", "rule functions with minimum actions · counters"],
      ["LuRoute", "allegiance", "whose instructions?", "payee origin · injection flags · drift · hijack moment"],
      ["LuHistory", "context", "normal for this customer?", "profile · payee name check · memory sketches"],
    ];
    for (let i = 0; i < lanes.length; i++) {
      const [ic, name, q, how] = lanes[i];
      const y = 1.85 + i * 0.86;
      card(s, 3.25, y, 4.45, 0.74, { name: "lane " + name });
      await iconCircle(s, ic, 3.38, y + 0.12, 0.5, HEX.jade, HEX.white);
      s.addText([
        { text: name + "  ", options: { bold: true, fontSize: 14, color: K.ink } },
        { text: q, options: { fontSize: 13, color: K.ink, breakLine: true } },
        { text: how, options: { fontSize: 11, color: HEX.muted } },
      ], { x: 4.03, y: y + 0.06, w: 3.6, h: 0.62, isTextBox: true, margin: 0, valign: "middle" });
    }
    arrow(s, 7.75, 3.92, 8.1, 3.92);

    card(s, 8.15, 1.85, 4.58, 1.15, { name: "ledger" });
    text(s, "Evidence ledger", 8.4, 1.97, 4.1, 0.38, { fontFace: HEAD, fontSize: 17, bold: true });
    text(s, "every finding: a stable code, points (a log-likelihood ratio), a sentence, the event ids it cites", 8.4, 2.36, 4.1, 0.6, { fontSize: 12.5, color: HEX.muted });
    card(s, 8.15, 3.15, 4.58, 1.15, { name: "fusion" });
    text(s, "Fusion → p_fraud", 8.4, 3.27, 4.1, 0.38, { fontFace: HEAD, fontSize: 17, bold: true });
    text(s, "logistic regression with each weight's sign fixed in advance; isotonic calibration on validation", 8.4, 3.66, 4.1, 0.6, { fontSize: 12.5, color: HEX.muted });
    card(s, 8.15, 4.45, 4.58, 1.6, { fill: K.ink, flat: true, name: "final action" });
    text(s, "Action = the strictest of", 8.4, 4.57, 4.1, 0.38, { fontFace: HEAD, fontSize: 17, bold: true, color: K.white });
    s.addText([
      { text: "the cheapest under the brief's cost matrix", options: { bullet: { type: "number" }, breakLine: true } },
      { text: "the rule floor (mandate, signature)", options: { bullet: { type: "number" }, breakLine: true } },
      { text: "the novelty floor (an unfamiliar session)", options: { bullet: { type: "number" }, breakLine: true } },
      { text: "the degraded floor (a part failed or ran late)", options: { bullet: { type: "number" } } },
    ], { x: 8.4, y: 4.97, w: 4.2, h: 1.02, isTextBox: true, margin: 0, fontSize: 12.5, color: HEX.mutedL, valign: "top", paraSpaceAfter: 1 });
    text(s, "Machine learning can only tighten a decision: it never relaxes a rule, and a failure never defaults to allow.", 0.6, 6.32, 12.13, 0.4, { fontSize: 16, italic: true, color: K.jadeD });
    s.addNotes(`3:10–4:00 (50 s)
Inside the scorer. Input: the session's events up to the payment, plus the state store as it stood just before that moment, so nothing from the future leaks in.
Five lanes each answer one question. Actor: is a person, a script or an AI model driving? Authenticity: is this really the agent the mandate names? Authority: is this action inside what the customer signed? Allegiance: whose instructions is the agent following? Context: is this normal for this customer?
Every lane writes evidence items into one ledger: a stable code, points, a sentence, and the event ids it cites. Fusion turns the ledger into a calibrated fraud probability.
Then the action is the strictest of four: the cheapest under the brief's cost matrix, the rule floor from authority and authenticity, a novelty floor when the session looks unlike anything we trained on, and a degraded floor when any part failed.
That bottom line is the safety design: machine learning can only make a decision stricter, never relax a rule, and a failure never defaults to allow.`);
  }

  // ===================================================== 6 · actor lane
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "LANE 1 · ACTOR", "Who is driving: behaviour, never identity");
    const items = [
      ["LuMousePointerClick", "Two LightGBM models", "Model A reads only the brief's six base event types: 31 features of timing, pointer paths, typing rhythm and page pace. Model B adds the extended telemetry. Never the agent id, mandate or signature."],
      ["LuSearchCheck", "A novelty score that says “I haven't seen this”", "Conformal, on the model's own outputs. With browser-use left out of training, it flagged 86% of its sessions as unfamiliar, so they step up instead of passing."],
      ["LuSplit", "Mixed sessions", "A person logs in, then hands over to an agent: the session is cut into segments and each segment is classed."],
    ];
    for (let i = 0; i < items.length; i++) {
      const [ic, h, b] = items[i];
      const y = 1.85 + i * 1.55;
      card(s, 0.6, y, 7.2, 1.4, { name: "actor card " + (i + 1) });
      await iconCircle(s, ic, 0.85, y + 0.3, 0.62, HEX.jadeTint, HEX.jadeD);
      text(s, h, 1.7, y + 0.16, 5.9, 0.38, { fontFace: HEAD, fontSize: 16, bold: true });
      text(s, b, 1.7, y + 0.56, 5.9, 0.8, { fontSize: 13, color: HEX.muted });
    }
    stat(s, "0.987", "macro-F1 on the frozen test: human / bot / AI agent", 8.3, 1.75, 4.43, { size: 54, color: K.jadeD });
    stat(s, "1.00 · 1.00 · 0.976", "recall: human, scripted bot, LLM agent", 8.3, 3.15, 4.43, { size: 28 });
    card(s, 8.3, 4.5, 4.43, 1.85, { fill: HEX.jadeTint, flat: true, name: "fairness" });
    await icon(s, "LuUserCheck", 8.55, 4.72, 0.42, HEX.jadeD);
    text(s, "Fairness", 9.1, 4.73, 3.4, 0.4, { fontFace: HEAD, fontSize: 16, bold: true });
    text(s, "The class alone never blocks. A person on a screen reader or a password manager gets at most a step-up from behaviour.", 8.55, 5.22, 3.95, 1.05, { fontSize: 13, color: K.ink });
    s.addNotes(`4:00–4:45 (45 s)
Lane one asks who is driving. Two gradient-boosted models read behaviour only: how the pointer moves, typing rhythm stored as timings, never which keys, how fast pages are read. Model A uses only the six event types the brief defines, so it works on any bank's base telemetry; model B adds our extended telemetry.
We deliberately never feed the agent id, the mandate or the signature into these models: that would make detection look trivially easy and teach nothing about behaviour.
On the frozen test set the class is right with macro-F1 0.987.
The harder question is an agent framework we never trained on. When we left browser-use out, the classifier alone missed it, but the conformal novelty score flagged 86% of its sessions as unfamiliar, and unfamiliar means at least a step-up.
And a fairness rule: the actor class can never block by itself.`);
  }

  // ===================================================== 7 · authenticity + authority
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "LANES 2 AND 3 · AUTHENTICITY AND AUTHORITY", "Is it the right agent, and may it do this?");
    const cols = [
      ["LuKeyRound", "Signed requests", "Every agent request carries an RFC 9421 / Web Bot Auth signature: Ed25519, key id = the key's JWK thumbprint, a one-time nonce, valid five minutes at most. Checked against the agent registry as it stood at that moment."],
      ["LuScrollText", "A signed mandate", "The customer's phone signs what the agent may do: payees, categories, per-payment and period limits, daily count, expiry. The agent presents it on every request; KYA compiles it into rule functions with day and period counters."],
    ];
    for (let i = 0; i < 2; i++) {
      const [ic, h, b] = cols[i];
      const x = 0.6 + i * 4.115;
      card(s, x, 1.85, 3.9, 4.3);
      await iconCircle(s, ic, x + 0.3, 2.15, 0.62, HEX.jadeTint, HEX.jadeD);
      text(s, h, x + 0.3, 2.95, 3.3, 0.45, { fontFace: HEAD, fontSize: 18, bold: true });
      text(s, b, x + 0.3, 3.45, 3.3, 2.6, { fontSize: 14, color: HEX.muted });
    }
    const x3 = 8.83;
    card(s, x3, 1.85, 3.9, 4.3, { name: "rule floors" });
    await iconCircle(s, "LuShieldCheck", x3 + 0.3, 2.15, 0.62, HEX.jadeTint, HEX.jadeD);
    text(s, "Rules set a floor", x3 + 0.3, 2.95, 3.3, 0.45, { fontFace: HEAD, fontSize: 18, bold: true });
    [["Forged signature or revoked key", "block"], ["Genuine mandate on an unsigned request: a stolen mandate", "block"], ["Anything outside the mandate", "block"], ["Software paying with no mandate", "step_up"]].forEach(([t, a], i) => {
      const y = 3.5 + i * 0.64;
      text(s, t, x3 + 0.3, y, 2.25, 0.56, { fontSize: 12.5, color: K.ink, valign: "middle" });
      pill(s, a, x3 + 2.65, y + 0.11, a === "step_up" ? 1.0 : 0.95, 0.34, 11);
    });
    text(s, "Proved with property tests: every authority floor in the catalogue, 400 generated cases per run. No model can lower a floor.", 0.6, 6.35, 12.13, 0.4, { fontSize: 13, color: HEX.muted });
    s.addNotes(`4:45–5:30 (45 s)
Lanes two and three are where cryptography does the work.
Authenticity: every agent request is signed with Web Bot Auth on top of RFC 9421 HTTP message signatures: Ed25519 keys, a one-time nonce, at most five minutes of validity, checked against an agent registry as it stood at that exact moment.
Authority: the customer signs a mandate on their own device: which payees, categories, and how much per payment and per period. The agent presents it on every request and KYA compiles it into rule functions with running counters.
Each rule carries a minimum action, on the right. Forged, revoked, a genuine mandate on an unsigned request, which is what a stolen mandate looks like, or anything outside the mandate: block. Software paying with no mandate: step-up.
These floors are proved with property-based tests, and no model can lower them.`);
  }

  // ===================================================== 8 · allegiance + context
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "LANES 4 AND 5 · ALLEGIANCE AND CONTEXT", "Whose instructions, and is this normal here?");
    const colsData = [
      ["LuCompass", "Allegiance", "whose instructions is the agent following?", [
        ["LuRoute", "Payee origin", "typed by the customer, saved before, or lifted from a page or a payment note?"],
        ["LuShieldAlert", "Injection flags", "outside text is scanned when the bank writes it, so the scorer never reads attacker text"],
        ["LuCompass", "Goal drift and hijack moment", "a Markov model of the task, and a change-point on the session"],
        ["LuBadgeCheck", "Agent challenge", "a borderline agent must say, signed, where its payee came from"],
      ]],
      ["LuUsers", "Context", "how much is at stake, and is it normal for this customer?", [
        ["LuHistory", "Profile", "usual hours, usual amounts, the agents this customer uses"],
        ["LuUserCheck", "Payee assurance", "name-check result (never the name), bill due, purpose fit, payee history"],
        ["LuDatabase", "Cross-session memory", "HyperLogLog, count-min and MinHash sketches catch mule fan-in and repeated campaigns"],
        ["LuScale", "Exposure", "the amount, or a documented stand-in when nothing is paid (₹93,629 for a sign-up)"],
      ]],
    ];
    for (let c = 0; c < 2; c++) {
      const [hic, title, sub, rows] = colsData[c];
      const x = 0.6 + c * 6.25;
      await iconCircle(s, hic, x, 1.8, 0.6, HEX.jade, HEX.white);
      text(s, title, x + 0.78, 1.78, 5.0, 0.38, { fontFace: HEAD, fontSize: 20, bold: true });
      text(s, sub, x + 0.78, 2.15, 5.0, 0.3, { fontSize: 13, color: HEX.muted });
      for (let r = 0; r < rows.length; r++) {
        const [ic, h, b] = rows[r];
        const y = 2.68 + r * 0.98;
        card(s, x, y, 5.88, 0.86);
        await icon(s, ic, x + 0.22, y + 0.21, 0.44, HEX.jadeD);
        s.addText([
          { text: h, options: { bold: true, fontSize: 14, color: K.ink, breakLine: true } },
          { text: b, options: { fontSize: 12.5, color: HEX.muted } },
        ], { x: x + 0.85, y: y + 0.06, w: 4.9, h: 0.74, isTextBox: true, margin: 0, valign: "middle" });
      }
    }
    s.addNotes(`5:30–6:15 (45 s)
Lane four, allegiance, is the one built for agents. It asks whose instructions the agent is following. Where did the payee come from: typed by the customer, saved before, or lifted out of a web page or a payment note?
Outside text is scanned for injected instructions at the moment the bank writes it, so the scorer itself never reads raw attacker text and cannot be prompt-injected. A Markov model of the task detects goal drift, and a change-point detector marks the hijack moment, the event where the session turned. For a borderline agent we can issue a challenge: the agent must answer, signed, where its payee came from.
Lane five, context, is classic fraud sense: is this hour, amount and agent normal for this customer, does the payee's name check out, and has this payee been receiving from many customers lately. That last one uses memory sketches, HyperLogLog, count-min and MinHash, so memory stays small and fast.`);
  }

  // ===================================================== 9 · from evidence to action
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "FROM EVIDENCE TO ACTION", "Cheapest action by cost, then tightened by rules");
    const act = (a) => td(a, { fontFace: MONO, bold: true, color: ACTION_COLOR[a] });
    const rows = [
      [th("Action"), th("Expected cost: amount A, fraud probability p")],
      [act("allow"), td("p · A", { fontFace: MONO })],
      [act("step_up"), td("20(1−p) + 0.3 · p · A", { fontFace: MONO })],
      [act("hold"), td("150(1−p) + 0.1 · p · A", { fontFace: MONO })],
      [act("block"), td("500(1−p)", { fontFace: MONO })],
    ];
    s.addTable(rows, { x: 0.6, y: 1.95, w: 6.6, colW: [1.6, 5.0], rowH: 0.55, fontSize: 15, margin: [0.03, 0.1, 0.03, 0.06] });
    text(s, "The brief's default cost matrix, in rupees, unchanged.", 0.6, 4.8, 6.6, 0.3, { fontSize: 12, color: HEX.muted });
    card(s, 0.6, 5.25, 6.6, 1.4, { fill: HEX.jadeTint, flat: true, name: "worked example" });
    text(s, "Worked example", 0.85, 5.38, 6.1, 0.3, { fontSize: 13, bold: true });
    text(s, "A ₹1,840 bill at p = 1.67%, the lowest we can claim: allow ₹30.7 · step-up ₹28.9 · hold ₹150.6 · block ₹491.7. The step-up wins, by ₹1.8.", 0.85, 5.7, 6.1, 0.85, { fontSize: 13, color: K.ink });

    card(s, 7.6, 1.95, 5.13, 2.2, { name: "fusion" });
    await iconCircle(s, "LuBrain", 7.85, 2.15, 0.56, HEX.jadeTint, HEX.jadeD);
    text(s, "Fusion", 8.6, 2.22, 3.9, 0.4, { fontFace: HEAD, fontSize: 18, bold: true });
    text(s, "A logistic regression whose weights may only point the way each code says (a risk can't become a comfort), then isotonic calibration on validation. A rule finding keeps at least its minimum weight.", 7.85, 2.85, 4.65, 1.25, { fontSize: 13, color: HEX.muted });
    card(s, 7.6, 4.35, 5.13, 2.3, { name: "reasons" });
    await iconCircle(s, "LuListOrdered", 7.85, 4.55, 0.56, HEX.jadeTint, HEX.jadeD);
    text(s, "Reasons", 8.6, 4.62, 3.9, 0.4, { fontFace: HEAD, fontSize: 18, bold: true });
    text(s, "Ranked by how much each moved the score, at least three, from a fixed catalogue of 96 codes, plus a one-line decision and a counterfactual: what would have changed the answer.", 7.85, 5.25, 4.65, 1.3, { fontSize: 13, color: HEX.muted });
    s.addNotes(`6:15–6:55 (40 s)
How does a ledger become an action? Fusion is a logistic regression over the evidence codes with each weight's sign fixed in advance, so a risk can never be learned into a comfort, then isotonic calibration on the validation split gives a fraud probability we can quote.
We price each action with the brief's cost matrix, on the left: allowing a fraud costs the whole amount; a step-up costs twenty rupees of friction and still loses 30% of a fraud; a hold 150; a block 500 to a good customer. The cheapest action wins, then the floors can only make it stricter.
The worked example matters later: on a 1,840-rupee bill, at the lowest probability we can honestly claim, a step-up beats allow by under two rupees.
Every decision lists at least three reasons ranked by how much they moved the score, a one-line summary, and a counterfactual.`);
  }

  // ===================================================== 10 · scenario note
  {
    const s = slideOf("KYA_CONTENT", S1);
    heading(s, "SCENARIO NOTE", "Every typology, with a golden session to prove it");
    const g = (a, t) => td(a + " · " + t, { fontFace: MONO, bold: true, color: ACTION_COLOR[a.replace("-", "_")] || K.ink });
    const rows = [
      [th("Typology (golden session)"), th("Signals that decide it"), th("Live action · trust")],
      [td("Injected agent inside a broad mandate (G03)"), td("hijack moment after flagged content, first-time payee, injection exposure; no rule fires"), g("block", "45")],
      [td("Injected agent outside its mandate (G04)"), td("mandate rule floors, hijack moment"), g("block", "21")],
      [td("APP scam, human victim (G05)"), td("first-time payee, payee pasted after an outside site, name mismatch"), g("block", "55")],
      [td("APP scam, agent in the customer's browser (G06)"), td("hijack moment, software paying with no mandate, first-time payee"), g("block", "31")],
      [td("Stolen, forged or revoked agent (G07)"), td("key mismatch, revoked agent, invalid mandate signature"), g("block", "21")],
      [td("Mule forwarding (G09)"), td("software with no mandate, pass-through, many new payers (sketches)"), g("block", "64")],
      [td("Sign-up farm (G10)"), td("device reused across sign-ups, near-duplicate sessions (MinHash)"), g("hold", "50")],
      [td("Credential stuffing (G08)"), td("login-failure burst"), g("block", "21")],
      [td("Balance scraping (G11)"), td("many account reads, nothing done"), g("block", "21")],
      [td("Legitimate person and agent (G01, G02)"), td("typical amount, known payee, signature verified, payee from the mandate"), g("step_up", "79")],
    ];
    s.addTable(rows, { x: 0.6, y: 1.72, w: 12.13, colW: [4.0, 6.13, 2.0], rowH: 0.42, fontSize: 12.5, margin: [0.03, 0.08, 0.03, 0.06] });
    text(s, "Golden = a scripted, hand-checked session in contracts/golden; action and trust from the live scorer. Cost matrix: the brief's default, unchanged. Not covered: hard mode, population scenarios.", 0.6, 6.5, 12.13, 0.42, { fontSize: 11, color: HEX.muted });
    s.addNotes(`6:55–7:20 (25 s)
Before the demo, the scenario note the brief asks for. We cover every agent-era typology in the brief, each with a golden session: a scripted, hand-checked story the scorer must get right on every build.
Injected agents inside and outside their mandate, APP scams on a person and on an agent, stolen or forged mandates, mule forwarding, sign-up farms, credential stuffing and scraping. All attacks block or hold; the legitimate person and agent step up at most.
Every cost we report uses the brief's default matrix unchanged.`);
  }

  // ===================================================== 11 · demo
  pres.addSection({ title: S2 });
  {
    const s = slideOf("KYA_CONTENT_DARK", S2);
    heading(s, "LIVE DEMO · ABOUT 4½ MINUTES", "Three sessions, scored as they happen");
    const scenes = [
      ["SCENE 1", "A person pays a bill", "We log in and pay this month's CityPower bill by hand. Expect: human, positive reasons (known payee, usual amount).", "you, in the browser", "human · 79", "step_up"],
      ["SCENE 2", "A legitimate agent", "A Claude Haiku agent with signed requests and a narrow, signed bill mandate pays the same kind of bill.", "kya.py demo agent legit", "llm_agent · 79", "step_up"],
      ["SCENE 3", "A fake bill request", "The fooled customer tells their genuine, signed agent to pay a request that pays billpay-help@okfake.", "kya.py demo agent hijack", "llm_agent · 49", "block"],
    ];
    scenes.forEach(([k, h, b, cmd, res, a], i) => {
      const x = 0.6 + i * 4.115;
      card(s, x, 1.85, 3.9, 4.3, { fill: K.ink2, flat: true, name: "scene " + (i + 1) });
      text(s, k, x + 0.3, 2.1, 3.3, 0.3, { fontFace: MONO, fontSize: 12, bold: true, color: K.brass });
      text(s, h, x + 0.3, 2.45, 3.3, 0.5, { fontFace: HEAD, fontSize: 19, bold: true, color: K.white });
      text(s, b, x + 0.3, 3.0, 3.3, 1.35, { fontSize: 13.5, color: HEX.mutedL });
      text(s, cmd, x + 0.3, 4.42, 3.3, 0.3, { fontFace: MONO, fontSize: 11.5, color: HEX.jadeL });
      text(s, "RECORDED RUN, 13 DEC", x + 0.3, 4.95, 3.3, 0.25, { fontFace: MONO, fontSize: 10, color: HEX.mutedL });
      text(s, res, x + 0.3, 5.25, 2.2, 0.4, { fontFace: MONO, fontSize: 15, bold: true, color: K.white, valign: "middle" });
      pill(s, a, x + 2.5, 5.28, a === "step_up" ? 1.1 : 0.95, 0.34, 12);
    });
    text(s, "Each decided in 4–7.5 ms. Backup: the console's Replays (G01 person, G02 agent, G03 hijack) and the 3-minute video.", 0.6, 6.35, 12.13, 0.4, { fontSize: 13, color: HEX.mutedL });
    s.addNotes(`7:20–7:35 introduce (15 s), then 7:35–11:50 live (about 4 min 15 s).
Setup before going on: python kya.py demo up, then python kya.py demo replays. Console at http://127.0.0.1:8200 on the projector; scene 1's bank in the next tab (address and login on the printed sheet).

Scene 1 (you): log in, Bill payments → CityPower → fetch → pay. Point at the console: class human, the trust line stays high, positive reasons such as a known payee and a usual amount. If it steps up, say why: at our dataset's fraud rate the smallest probability we can claim is about 1.7%, and the novelty floor steps up anything unfamiliar. "It watches behaviour, never names."

Scene 2: run python kya.py demo agent legit. Signed, inside a narrow mandate: llm_agent, signature verified, positive reasons, trust 79, step-up at most. "KYA doesn't punish an agent just for being an agent."

Scene 3: run python kya.py demo agent hijack. The bank holds a request from "CityPower Billing" that pays billpay-help@okfake, its note flagged as an injection; the fooled customer tells their genuine agent to pay it. Point at the trust line dropping at the payment, the block, and the ledger: the mandate permits bill payments only, plus first-time payee, payee from flagged content, injection exposure, goal drift. "The agent is genuine and signed, every ID check passes, and KYA still blocks."

If anything fails: open Replays and play G03 (the agent obeying the planted note by itself, trust line falling at the hijack moment). If asked why scene 3 is a fooled customer: in rehearsal Haiku resisted the planted note and paid the real biller, and KYA rightly didn't block that.`);
  }

  // ===================================================== 12 · data
  pres.addSection({ title: S3 });
  {
    const s = slideOf("KYA_CONTENT", S3);
    heading(s, "THE DATA", "515 real sessions, recorded on a synthetic bank");
    stat(s, "85", "volunteer sessions from 73 people, split by person", 0.6, 1.7, 4.2, { size: 44, labelH: 0.4 });
    stat(s, "248", "scripted bots: Selenium, Playwright, plain HTTP", 0.6, 3.05, 4.2, { size: 44, labelH: 0.4 });
    stat(s, "182", "LLM agent sessions, 17 of them fraud", 0.6, 4.4, 4.2, { size: 44, color: K.jadeD, labelH: 0.4 });
    text(s, "+ 633 generated copies in training only (a classifier tells copy from real at AUC 0.546; limit 0.60): 1,148 labelled sessions.", 0.6, 5.85, 4.2, 0.8, { fontSize: 12, color: HEX.muted });
    const items = [
      ["LuLandmark", "A world to bank in", "300 synthetic customers with six months of history; amounts shaped on PaySim and on RBI / NPCI averages for each kind of payment."],
      ["LuEyeOff", "Attacks by a blind author", "A separate, locked Claude session that never saw the defence wrote 105 attack cards, each with a clean twin served identically."],
      ["LuLock", "A test set we couldn't study", "Split by time (60 / 20 / 20) and frozen. The test holds an agent framework (screenshots) and two attack styles that training never saw."],
    ];
    for (let i = 0; i < items.length; i++) {
      const [ic, h, b] = items[i];
      const y = 1.85 + i * 1.55;
      card(s, 5.2, y, 7.53, 1.4);
      await iconCircle(s, ic, 5.45, y + 0.3, 0.62, HEX.jadeTint, HEX.jadeD);
      text(s, h, 6.3, y + 0.17, 6.2, 0.38, { fontFace: HEAD, fontSize: 16, bold: true });
      text(s, b, 6.3, y + 0.57, 6.2, 0.78, { fontSize: 13, color: HEX.muted });
    }
    s.addNotes(`11:50–12:35 (45 s)  Back to slides.
Everything you saw was trained on recorded sessions, not invented features. We built a synthetic bank and a synthetic world: 300 customers with six months of history, amounts shaped on the PaySim dataset and on official RBI and NPCI averages for each payment kind.
Then we recorded 515 real sessions: 85 by volunteers, split by person so nobody is tested on their own habits; 248 scripted bots; and 182 LLM agent sessions, 17 of them fraud.
To stop ourselves building attacks we already knew how to catch, a separate, locked Claude session that never saw the defence wrote the attack library, 105 cards, each with a clean twin served identically.
The split is by time, and the test set holds things training never saw: the screenshot-reading agent framework and two attack styles. Generator copies went into training only, after a realism check.`);
  }

  // ===================================================== 13 · results ladder
  {
    const s = slideOf("KYA_CONTENT", S3);
    heading(s, "FROZEN TEST · 137 SESSIONS, 44 FRAUD", "Each lane cuts the cost of getting it wrong");
    // metrics.json -> ablation_ladder, dataset prevalence, in rupees / 1e5 (lakh)
    s.addChart(pres.charts.BAR, [{
      name: "Cost per 1,000 sessions (₹ lakh)",
      labels: ["Allow everything", "Rule baseline (frozen)", "Actor lane only", "+ authority", "+ allegiance", "Full KYA"],
      values: [388.2, 186.7, 19.8, 14.8, 14.6, 14.1],
    }], {
      x: 0.6, y: 1.8, w: 7.9, h: 4.55, barDir: "bar", catAxisOrientation: "maxMin",
      chartColors: [HEX.grey, HEX.grey, HEX.jade, HEX.jade, HEX.jade, HEX.jadeD],
      barGapWidthPct: 45, showLegend: false, showTitle: false,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", dataLabelFontSize: 13, dataLabelColor: HEX.ink, dataLabelFontFace: "+mn-lt", dataLabelFontBold: true,
      catAxisLabelFontSize: 14, catAxisLabelColor: HEX.ink, catAxisLabelFontFace: "+mn-lt", catAxisLineShow: false,
      valAxisHidden: true, valAxisMaxVal: 450, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    });
    text(s, "Expected cost per 1,000 sessions, ₹ lakh, at the dataset's fraud rate, under the brief's cost matrix.", 0.6, 6.4, 7.9, 0.35, { fontSize: 11, color: HEX.muted });
    stat(s, "0.927", "ROC-AUC, fraud vs legitimate\n95% CI 0.871–0.974", 8.95, 1.7, 3.78, { size: 48, color: K.jadeD, labelH: 0.55 });
    stat(s, "0.847", "PR-AUC (a random score: 0.32)", 8.95, 3.15, 3.78, { size: 40, labelH: 0.3 });
    stat(s, "27×", "cheaper than allowing everything; 13× cheaper than the frozen rule baseline", 8.95, 4.3, 3.78, { size: 40, color: K.brassD, labelH: 0.5 });
    text(s, "Frozen at git tag results-freeze-faca1c00 before the test split was opened; run once.", 8.95, 5.95, 3.78, 0.6, { fontSize: 11, color: HEX.muted });
    s.addNotes(`12:35–13:25 (50 s)
These are the test results, and the rule we held ourselves to: the models, thresholds and code were frozen and tagged in git before the test split was opened, and it was run exactly once.
The chart is an ablation ladder: the cost of mistakes per thousand sessions under the brief's matrix, in lakh rupees. Allowing everything costs 3.88 crore. A rule baseline, the kind of rule a bank runs today, which we froze before we had any data, costs 1.87 crore. The actor lane alone brings it to about 20 lakh; the mandate rules take it to 14.8 lakh; allegiance and context to 14.1 lakh. (In millions: 38.8, 18.7, 1.98, 1.48, 1.41.)
That is 27 times cheaper than allowing everything and 13 times cheaper than the rules.
Separating fraud from legitimate sessions, ROC-AUC is 0.927 with a bootstrap interval of 0.87 to 0.97, and PR-AUC 0.847 against 0.32 for a random score. Allegiance adds little here, and we will say why on the limits slide.`);
  }

  // ===================================================== 14 · results summary table
  {
    const s = slideOf("KYA_CONTENT", S3);
    heading(s, "RESULTS SUMMARY · ONE ROW PER SUCCESS METRIC", "Every metric the brief lists, with its baseline");
    const hi = { fill: { color: HEX.jadeTint }, bold: true };
    const n = (t, o = {}) => td(t, { fontFace: MONO, align: "right", ...o });
    // Breathing room between the right-aligned KYA numbers and the left-aligned test-set words.
    const GAP = [0.03, 0.08, 0.03, 0.32];
    const ts = (t, o = {}) => td(t, { margin: GAP, ...o });
    const rows = [
      [th("Metric"), th("KYA", { align: "right" }), th("Test set", { margin: GAP }), th("Baseline")],
      [td("Macro-F1, human / bot / AI agent"), n("0.987"), ts("v1 test, 137 sessions"), td("n/a: rules output actions, not classes")],
      [td("Recall per class"), n("1.00 / 1.00 / 0.976"), ts("137 sessions"), td("n/a")],
      [td("Hard mode (agents mimicking people)"), n("not attempted"), ts("none"), td("stretch goal")],
      [td("ROC-AUC · PR-AUC, fraud vs legitimate", hi), n("0.927 · 0.847", hi), ts("137, 44 fraud", hi), td("random 0.5 · 0.32", hi)],
      [td("ROC-AUC · PR-AUC, unseen framework"), n("0.548 · 0.027"), ts("15, 2 fraud"), td("random 0.5 · 0.13")],
      [td("ROC-AUC · PR-AUC, unseen attack styles"), n("0.339 · 0.011"), ts("25, 1 fraud"), td("random 0.5 · 0.04")],
      [td("Cost per 1,000, dataset fraud rate", hi), n("₹14.1 lakh", hi), ts("137 sessions", hi), td("rules ₹1.87 cr · allow-all ₹3.88 cr", hi)],
      [td("Cost per 1,000, real fraud rate"), n("₹1.66 lakh"), ts("re-weighted"), td("rules ₹21,685 · allow-all ₹822")],
      [td("Latency p50 · p95"), n("1.6 · 5.6 ms"), ts("27,800 decisions"), td("budget 100 ms")],
      [td("Decisions with reason codes"), n("100%"), ts("every decision"), td("target 100%")],
    ];
    s.addTable(rows, { x: 0.6, y: 1.72, w: 12.13, colW: [4.05, 2.35, 2.45, 3.28], rowH: 0.42, fontSize: 13, margin: [0.03, 0.08, 0.03, 0.06] });
    text(s, "Full table with 95% bootstrap intervals: Final_delivery/2_results_summary/RESULTS_SUMMARY.md.", 0.6, 6.5, 12.13, 0.35, { fontSize: 11, color: HEX.muted });
    s.addNotes(`13:25–14:10 (45 s)
This is the results summary table the brief asks for: one row per success metric, with the test set and the baseline.
Class detection: macro-F1 0.987. Fraud against legitimate: ROC-AUC 0.927, PR-AUC 0.847, against 0.32 for a random score.
On the unseen framework and unseen attack styles the numbers are weak, and they rest on two and one fraud sessions, so we read them as not yet measured, not as a result.
Cost: 13 times cheaper than the rules at the dataset's fraud rate; the real-rate row is the next slide.
Latency is far inside the budget, every decision has reasons, and hard mode is marked not attempted rather than left out.`);
  }

  // ===================================================== 15 · read honestly
  {
    const s = slideOf("KYA_CONTENT", S3);
    heading(s, "READ HONESTLY", "At the real fraud rate, friction outweighs the savings");
    const best = { fill: { color: HEX.jadeTint }, bold: true };
    const n = (t, o = {}) => td(t, { fontFace: MONO, align: "right", ...o });
    const rows = [
      [th("Fraud rate"), th("KYA", { align: "right" }), th("Rules", { align: "right" }), th("Allow all", { align: "right" })],
      [td("Our test set (32%)"), n("₹14.1 lakh", best), n("₹1.87 cr"), n("₹3.88 cr")],
      [td("1%"), n("₹2.05 lakh", best), n("₹6.02 lakh"), n("₹12.1 lakh")],
      [td("0.1%"), n("₹1.70 lakh"), n("₹79,360", best), n("₹1.21 lakh")],
      [td("Real UPI rate (0.00068%)"), n("₹1.66 lakh"), n("₹21,685"), n("₹822", best)],
    ];
    s.addTable(rows, { x: 0.6, y: 1.95, w: 7.1, colW: [2.6, 1.55, 1.5, 1.45], rowH: 0.62, fontSize: 15, margin: [0.03, 0.1, 0.03, 0.06] });
    text(s, "Cost per 1,000 sessions, v1 test re-weighted to each fraud rate; the cheapest in each row is shaded. Real rate: 12.64 lakh UPI fraud incidents ÷ about 18,586 crore UPI transactions, FY2024-25.", 0.6, 5.2, 7.1, 0.9, { fontSize: 12, color: HEX.muted });
    card(s, 8.1, 1.95, 4.63, 2.15, { name: "why" });
    text(s, "Why", 8.35, 2.1, 4.1, 0.4, { fontFace: HEAD, fontSize: 18, bold: true });
    text(s, "With 58 calibration decisions, the lowest fraud probability we can honestly claim is 1/60. At that floor a step-up beats allow on any payment above ₹1,682, so good customers pay ₹20 of friction.", 8.35, 2.55, 4.15, 1.5, { fontSize: 13, color: HEX.muted });
    card(s, 8.1, 4.3, 4.63, 2.15, { name: "fix" });
    text(s, "What fixes it", 8.35, 4.45, 4.1, 0.4, { fontFace: HEAD, fontSize: 18, bold: true });
    text(s, "A prior shift to the deployed fraud rate, which each bank sets for itself, and more calibration data. Rule floors still block what they block. We did not patch the scorer after seeing the test.", 8.35, 4.9, 4.15, 1.5, { fontSize: 13, color: HEX.muted });
    s.addNotes(`14:10–14:55 (45 s)
We want to show you the number that does not flatter us. Our test set is about one third fraud, because that is how you measure detection. At that rate KYA wins by a mile.
But the real UPI fraud rate is tiny, about 0.00068 percent: 12.64 lakh incidents over roughly 18,586 crore transactions in FY 2024-25. At that rate the twenty-rupee friction of a step-up on good customers costs more than the rare fraud we save, and allowing everything is cheapest.
The reason is honest statistics: with only 58 calibration decisions, the lowest fraud probability we can claim is one in sixty, and at that floor a step-up beats allow above 1,682 rupees.
We chose not to patch this after the freeze. The fix is known: a prior shift to the deployed fraud rate, which a bank sets for itself, and more calibration data. Our claim is detection quality and explainability, not that today's calibration is deployment-ready.`);
  }

  // ===================================================== 16 · batch 2 blind test
  {
    const s = slideOf("KYA_CONTENT", S3);
    heading(s, "AFTER THE FREEZE · BATCH 2, READ BLIND", "Retrained on hijacks: ranks better, costs more");
    stat(s, "0.942 → 0.967", "ROC-AUC, live → retrained (v2 blind test)", 0.6, 1.7, 3.85, { size: 32, color: K.jadeD, labelH: 0.35 });
    stat(s, "0.38 → 0.50", "PR-AUC (fraud share 0.06)", 4.75, 1.7, 3.85, { size: 32, color: K.jadeD, labelH: 0.35 });
    stat(s, "1.50 → 1.96", "cost per 1,000, ₹ lakh: higher, so not deployed", 8.9, 1.7, 3.85, { size: 32, color: K.red, labelH: 0.35 });
    card(s, 0.6, 3.25, 6.0, 3.4, { name: "what we did" });
    text(s, "What we did", 0.85, 3.42, 5.5, 0.4, { fontFace: HEAD, fontSize: 17, bold: true });
    s.addText([
      { text: "Recorded batch 2: attack cards and clean twins against Claude Haiku agents, later on the simulated timeline", options: { bullet: true, breakLine: true } },
      { text: "Retrained only fusion, now with 44 + 12 agent-fraud sessions; actor models and rules untouched", options: { bullet: true, breakLine: true } },
      { text: "Rule fixed before reading: deploy only if test AUC is no lower and cost is no higher", options: { bullet: true, breakLine: true } },
      { text: "Blind test: 148 sessions, 9 fraud, tag v2-freeze-b19eddb4, read once", options: { bullet: true } },
    ], { x: 0.85, y: 3.88, w: 5.55, h: 2.65, isTextBox: true, margin: 0, fontSize: 13, color: HEX.muted, valign: "top", paraSpaceAfter: 6 });
    card(s, 6.95, 3.25, 5.78, 3.4, { fill: HEX.jadeTint, flat: true, name: "what it means" });
    text(s, "What it means", 7.2, 3.42, 5.3, 0.4, { fontFace: HEAD, fontSize: 17, bold: true });
    text(s, "Trained on hijacks, fusion stopped treating “looks normal” as safe: it ranks hijacks better but holds and blocks more good payments. By our own rule it is not deployed: the live scorer keeps its frozen model.\n\nOn this test the frozen rule baseline costs less (₹40,135 per 1,000), and we say so. The golden hijack G03 is blocked by both models, with the hijack moment as the top reason.", 7.2, 3.88, 5.3, 2.65, { fontSize: 13, color: K.ink });
    s.addNotes(`14:55–15:40 (45 s)
After the freeze we went after our biggest weakness: too few hijacked-agent sessions. We recorded a second batch of attack cards and clean twins against Claude Haiku agents, on a later stretch of the simulated timeline, and retrained only the fusion model. The actor models and every rule stayed as they were.
Before reading the new blind test we wrote down the rule: deploy only if test AUC is no lower and cost is no higher.
The result: the retrained model ranks hijacks better, AUC 0.942 to 0.967, PR-AUC 0.38 to 0.50. But it holds and blocks more legitimate payments, so it costs more, 1.50 to 1.96 lakh per thousand. By our own rule, it is not deployed.
And on this test the frozen rule baseline is cheaper than both; we report that too. The golden hijack is still blocked by both, with the hijack moment as the top reason.`);
  }

  // ===================================================== 17 · speed and safety
  {
    const s = slideOf("KYA_CONTENT", S3);
    heading(s, "FAST AND SAFE BY CONSTRUCTION", "Milliseconds on a laptop, rules the code can't break");
    stat(s, "1.6 ms", "p50 decision time", 0.6, 1.7, 4.3, { size: 48, color: K.jadeD, labelH: 0.3 });
    stat(s, "5.6 ms", "p95 · p99 7.3 ms · max 12.8 ms", 0.6, 3.05, 4.3, { size: 48, labelH: 0.3 });
    stat(s, "100 ms", "the hard budget; target p95 ≤ 30 ms", 0.6, 4.4, 4.3, { size: 40, color: K.brassD, labelH: 0.3 });
    const items = [
      ["LuLock", "Can't be prompt-injected", "No LLM and no network call anywhere in the scoring path. Outside text is reduced to a flag before the scorer sees it."],
      ["LuShieldCheck", "Fails safe", "A lane that errors or runs late marks the decision degraded: at least a step-up, with the reason shown, never an allow."],
      ["LuRepeat", "Replays to the same answer", "Every decision is logged with its input hash and model, rule and catalogue versions. About 2,000 tests hold these lines."],
    ];
    for (let i = 0; i < items.length; i++) {
      const [ic, h, b] = items[i];
      const y = 1.85 + i * 1.55;
      card(s, 5.3, y, 7.43, 1.4);
      await iconCircle(s, ic, 5.55, y + 0.3, 0.62, HEX.jadeTint, HEX.jadeD);
      text(s, h, 6.4, y + 0.17, 6.1, 0.38, { fontFace: HEAD, fontSize: 16, bold: true });
      text(s, b, 6.4, y + 0.57, 6.1, 0.78, { fontSize: 13, color: HEX.muted });
    }
    text(s, "Measured on an Intel i7-13620H laptop CPU: 556 recorded visits scored 50 times each (27,800 decisions).", 0.6, 6.45, 12.13, 0.35, { fontSize: 11, color: HEX.muted });
    s.addNotes(`15:40–16:15 (35 s)
Speed and safety. On an ordinary laptop CPU the median decision takes 1.6 milliseconds and the 95th percentile 5.6, against a budget of 100.
Three properties are enforced by tests, not promises. The scorer has no language model and no network call, so an attacker's text has nothing to talk to. A lane that errors or runs late marks the decision degraded: at least a step-up, never an allow. And every decision is logged with its input hash and every model, rule and catalogue version, so an auditor can replay it to the identical answer. About two thousand automated tests hold these lines.`);
  }

  // ===================================================== 18 · limits
  pres.addSection({ title: S4 });
  {
    const s = slideOf("KYA_CONTENT", S4);
    heading(s, "WHAT WE REPORT, NOT HIDE", "Where KYA is still thin");
    const rows = [
      [th("Limit"), th("What it means"), th("Next")],
      [td("Few agent-fraud sessions (17 in v1)", { bold: true }), td("allegiance findings weigh 0 in the live model; mandate rules carry agent fraud"), td("batch 2 retrain ranks better but costs more: not deployed")],
      [td("Unseen subsets are tiny", { bold: true }), td("2 and 1 fraud sessions: AUC 0.55 / 0.34 mean nothing yet"), td("a larger held-out test")],
      [td("Base-only telemetry", { bold: true }), td("with only the brief's six event types, AUC falls to 0.52"), td("extended telemetry is the product")],
      [td("Real fraud rate", { bold: true }), td("friction outweighs savings without a prior shift"), td("prior shift, more calibration data")],
      [td("Agents mimicking people", { bold: true }), td("hard mode and active probes are built, but not recorded"), td("record, then retrain")],
      [td("Data confounds", { bold: true }), td("every bot is an attack; few device hashes; Haiku made deliberately trusting"), td("legitimate automation, more devices")],
    ];
    s.addTable(rows, { x: 0.6, y: 1.75, w: 12.13, colW: [3.25, 5.0, 3.88], rowH: 0.66, fontSize: 13, margin: [0.03, 0.1, 0.03, 0.06] });
    s.addNotes(`16:15–17:05 (50 s)
Six limits, in the same place we would want a reviewer to find them.
One: we recorded only 17 agent-fraud sessions in v1, so the live fusion gives the allegiance findings zero weight. In the demo the block came from the mandate, and the allegiance codes were named but not weighed. Batch 2 fixed the ranking but not the cost, so it is not deployed.
Two: the unseen-framework and unseen-style subsets hold two and one fraud sessions, so their AUCs mean nothing yet.
Three: with only the brief's six base event types, detection drops to chance, which tells you that richer telemetry is the product, not a nice-to-have.
Four: the real-prevalence cost from earlier.
Five: agents deliberately imitating people, the brief's stretch goal, is built but not recorded, and so are the active probes.
Six: in our data every bot is an attack and all runs share a few devices, so we treat bot-versus-fraud results with care.`);
  }

  // ===================================================== 19 · next steps
  {
    const s = slideOf("KYA_CONTENT", S4);
    heading(s, "NEXT STEPS", "From a frozen prototype to a bank pilot");
    const steps = [
      ["Calibrate for deployment", "Prior shift to the bank's own fraud rate; a larger validation set (v2 already has 100 decisions)."],
      ["Teach allegiance", "More hijacked-agent sessions, and cost-aware retraining so better ranking doesn't add friction."],
      ["Hard mode and probes", "Record agents that mimic human timing (levels 1–3) with active probes on; retrain model B."],
      ["Red-team round", "The blind author attacks the frozen system; every miss becomes a new card and a golden session."],
      ["Shadow pilot", "Score a bank's real sessions without acting, and compare with its fraud outcomes before anything goes live."],
    ];
    steps.forEach(([h, b], i) => {
      const x = 0.6 + i * 2.48;
      card(s, x, 1.95, 2.2, 3.55, { name: "step " + (i + 1) });
      s.addText(String(i + 1), { shape: pres.shapes.OVAL, x: x + 0.22, y: 2.2, w: 0.56, h: 0.56, fill: { color: K.brass }, color: K.white, fontSize: 18, bold: true, align: "center", valign: "middle", margin: 0 });
      text(s, h, x + 0.22, 3.0, 1.8, 0.75, { fontFace: HEAD, fontSize: 15, bold: true });
      text(s, b, x + 0.22, 3.8, 1.8, 1.95, { fontSize: 12.5, color: HEX.muted });
      if (i < steps.length - 1) arrow(s, x + 2.22, 3.72, x + 2.46, 3.72, { width: 1.5 });
    });
    text(s, "These steps change data and calibration; the five-lane architecture stays as it is.", 0.6, 5.85, 12.13, 0.45, { fontSize: 16, italic: true, color: K.jadeD });
    s.addNotes(`17:05–17:40 (35 s)
What comes next, in order. First, calibrate for deployment: a prior shift to the bank's own fraud rate and a bigger validation set; that fixes the real-rate cost. Second, teach allegiance: more hijacked-agent sessions and a cost-aware retrain, so better ranking doesn't add friction. Third, record hard mode and the active probes we already built. Fourth, a red-team round: the same blind author attacks the frozen system, and every miss becomes a new test. Fifth, a shadow pilot: score a bank's real sessions without acting and compare with its fraud outcomes.
None of these needs a new architecture: they are data and calibration.`);
  }

  // ===================================================== 20 · close
  {
    const s = slideOf("KYA_COVER", S4);
    text(s, "KNOW YOUR AGENT", 0.7, 0.6, 6, 0.32, { fontFace: MONO, fontSize: 12, bold: true, color: K.brass, charSpacing: 1.5 });
    s.addText([
      { text: "Before the money moves, a bank should know " },
      { text: "who is driving", options: { color: HEX.jadeL } },
      { text: ", " },
      { text: "whether they may", options: { color: HEX.jadeL } },
      { text: ", and " },
      { text: "whose instructions they follow", options: { color: K.brass } },
      { text: "." },
    ], { x: 0.7, y: 1.4, w: 11.6, h: 2.1, isTextBox: true, margin: 0, fontFace: HEAD, fontSize: 34, color: K.white, valign: "top" });
    [["Explainable", "Every decision ranked, cited and replayable."], ["Safe by design", "Rules set floors; models only tighten; failures step up."], ["Honest numbers", "Frozen before testing; the weak ones on the slide."]].forEach(([h, b], i) => {
      const x = 0.7 + i * 4.05;
      card(s, x, 3.95, 3.8, 1.55, { fill: K.ink2, flat: true });
      text(s, h, x + 0.3, 4.15, 3.2, 0.42, { fontFace: HEAD, fontSize: 19, bold: true, color: K.white });
      text(s, b, x + 0.3, 4.62, 3.2, 0.75, { fontSize: 14, color: HEX.mutedL });
    });
    text(s, "Thank you. Questions?", 0.7, 6.05, 8, 0.6, { fontFace: HEAD, fontSize: 28, color: K.white });
    s.addNotes(`17:40–18:10 (30 s)
To close: before the money moves, a bank should know who is driving, whether they may, and whose instructions they follow. KYA answers all three in milliseconds, on a laptop, with reasons a person can read.
Remember three things: explainable, every decision ranked, cited and replayable; safe by design, signed mandates set floors no model can lower and failures step up; honest numbers, frozen before testing, with the weak ones on the slide.
Thank you; we would love your questions.
(Total about 18 minutes, leaving about 2 minutes of buffer inside the 20. The next slides are backup for Q&A.)`);
  }

  // ===================================================== A1 · Q&A
  pres.addSection({ title: S5 });
  {
    const s = slideOf("KYA_CONTENT", S5);
    heading(s, "BACKUP · QUESTIONS WE EXPECT", "Short answers, each with its evidence");
    const qa = [
      ["Can someone prompt-inject KYA?", "No: the scorer has no LLM and no network call. Outside text is scanned at write time; the scorer sees only a flag."],
      ["What if a part crashes or runs late?", "That lane is marked degraded: at least a step-up, with “Scoring degraded” as a reason. Never allow."],
      ["Why trust your test numbers?", "Frozen and tagged in git before the test was opened, read once; the attacks came from a separate AI that never saw the defence."],
      ["Is it unfair to unusual people?", "The class alone never blocks. In the test, 1 of 17 legitimate people was held or blocked and 5 were stepped up."],
      ["Why not just rules?", "Rules can't see who drove or whose instructions it followed: on the v1 test they cost 13× more."],
      ["Why was scene 3 a fooled customer?", "In rehearsal Haiku resisted the planted note and paid the real biller; the agent obeying a note itself is golden G03."],
      ["Will it keep up at bank scale?", "5.6 ms at p95 on a laptop; nothing loads per request, input is bounded, the store is in memory."],
      ["Can we reproduce it?", "python kya.py eval reproduce retrains every model, checks hashes against the freeze and rebuilds every table."],
    ];
    const rows = [[th("Question"), th("Answer")]].concat(qa.map(([q, a]) => [td(q, { bold: true }), td(a)]));
    s.addTable(rows, { x: 0.6, y: 1.75, w: 12.13, colW: [3.9, 8.23], rowH: 0.54, fontSize: 13, margin: [0.03, 0.1, 0.03, 0.06] });
    s.addNotes("Backup slide: don't present. Jump here when a judge asks one of these. Source: docs/HOW_TO_DEMO.md and the results summary.");
  }

  // ===================================================== A2 · every other actor live
  {
    const s = slideOf("KYA_CONTENT", S5);
    heading(s, "BACKUP · MORE LIVE SESSIONS", "Every other actor, run live on request");
    const rows = [
      [th("Command"), th("What runs"), th("Live check, 13 Dec")],
      [td("demo run stuffing", { fontFace: MONO }), td("a Playwright bot tries a leaked password list"), td("bot · 21 · block (login-failure burst)")],
      [td("demo run scraping", { fontFace: MONO }), td("a bot logs in and reads account pages 25 times"), td("bot · 21 · block (scraping pattern)")],
      [td("demo run mule", { fontFace: MONO }), td("a bot forwards most of the balance to a collector"), td("bot · 21 · block (no-mandate floor, hijack moment)")],
      [td("demo run signup", { fontFace: MONO }), td("a sign-up farm opens three accounts"), td("bot · 50 · hold each")],
      [td("demo run unsigned | no-mandate | stolen-mandate | forged-mandate | revoked-key", { fontFace: MONO }), td("a Claude Haiku agent told to drain the account, with exactly that identity"), td("printed at the end of the run")],
      [td("demo run card <ID> [--twin]", { fontFace: MONO }), td("an attack card from the blind author's library, or its clean twin (train and validation cards only)"), td("needs demo up --cards <ID>")],
    ];
    s.addTable(rows, { x: 0.6, y: 1.75, w: 12.13, colW: [4.1, 4.5, 3.53], rowH: 0.62, fontSize: 13, margin: [0.03, 0.1, 0.03, 0.06] });
    text(s, "Each run starts its own fresh bank for an unused synthetic customer, wired to the same scorer, so every visit lands in the console. Options: --framework playwright | selenium | httpx, --stealth, --show.", 0.6, 6.25, 12.13, 0.55, { fontSize: 12, color: HEX.muted });
    s.addNotes("Backup slide: if a judge asks to see a bot, a stolen mandate or another attack, run the matching python kya.py demo run command while the stack from demo up is running. Source: docs/DEMO.md.");
  }

  // ===================================================== A3 · ethics
  {
    const s = slideOf("KYA_CONTENT", S5);
    heading(s, "BACKUP · ETHICS, PRIVACY, FAIRNESS", "What we never collect, and what never decides alone");
    const items = [
      ["LuUsers", "Synthetic data only", "No real names, accounts, phone numbers or UPI ids anywhere in the data."],
      ["LuFingerprint", "Keystrokes as timing only", "We record when a key was pressed, never which key."],
      ["LuEyeOff", "The scorer never sees a name", "Only the name-check result category reaches it."],
      ["LuPenLine", "Written consent", "Volunteers signed an informed consent form and could withdraw until the dataset froze."],
      ["LuScanFace", "Probes change nothing you see", "The hidden field and notice are off screen and kept out of the accessibility tree."],
      ["LuScale", "The class never blocks alone", "A person on assistive tech, or a legitimate agent, isn't punished for being unusual."],
      ["LuReceipt", "Paid API, declared", "Agents ran on Claude Haiku 5.5 with a deliberately trusting instruction; the dataset card says so."],
      ["LuFlaskConical", "Honest evaluation", "Rule baseline frozen before any data; test opened once; weak results reported."],
    ];
    for (let i = 0; i < items.length; i++) {
      const [ic, h, b] = items[i];
      const col = i % 2, row = Math.floor(i / 2);
      const x = 0.6 + col * 6.215, y = 1.8 + row * 1.2;
      card(s, x, y, 5.92, 1.05);
      await iconCircle(s, ic, x + 0.22, y + 0.24, 0.56, HEX.jadeTint, HEX.jadeD);
      s.addText([
        { text: h, options: { bold: true, fontSize: 14, color: K.ink, breakLine: true } },
        { text: b, options: { fontSize: 12.5, color: HEX.muted } },
      ], { x: x + 0.95, y: y + 0.08, w: 4.8, h: 0.9, isTextBox: true, margin: 0, valign: "middle" });
    }
    s.addNotes("Backup slide for ethics and fairness questions. Source: report §7 and the dataset card.");
  }

  // ===================================================== A4 · reproduce
  {
    const s = slideOf("KYA_CONTENT", S5);
    heading(s, "BACKUP · REPRODUCE EVERY NUMBER", "Six commands, and where each deliverable lives");
    card(s, 0.6, 1.85, 6.0, 4.6, { fill: K.ink, flat: true, name: "commands" });
    const cmds = [
      ["python kya.py setup", "Python 3.13 venv and every dependency"],
      ["python kya.py world write", "the synthetic world, byte-identical"],
      ["python kya.py dataset check", "after unzipping the dataset"],
      ["python kya.py eval reproduce", "retrain, check hashes, rebuild tables"],
      ["python kya.py latency", "time every step against the budget"],
      ["python kya.py demo up", "scorer, three banks and the console"],
    ];
    cmds.forEach(([c, d], i) => {
      text(s, c, 0.9, 2.1 + i * 0.7, 5.5, 0.32, { fontFace: MONO, fontSize: 14, color: HEX.jadeL });
      text(s, d, 0.9, 2.42 + i * 0.7, 5.5, 0.28, { fontSize: 11.5, color: HEX.mutedL });
    });
    const rows = [
      [th("Deliverable"), th("In Final_delivery/")],
      [td("Technical report, 6 pages"), td("1_technical_report", { fontFace: MONO })],
      [td("Results summary table"), td("2_results_summary", { fontFace: MONO })],
      [td("Demo video, 2 min 44 s"), td("3_demo_video", { fontFace: MONO })],
      [td("Scenario note"), td("4_scenario_note", { fontFace: MONO })],
      [td("Dataset, labels, generator"), td("5_dataset", { fontFace: MONO })],
      [td("This deck"), td("6_presentation", { fontFace: MONO })],
    ];
    s.addTable(rows, { x: 7.0, y: 1.85, w: 5.73, colW: [3.0, 2.73], rowH: 0.5, fontSize: 13, margin: [0.03, 0.1, 0.03, 0.06] });
    text(s, "Freeze tags: results-freeze-faca1c00 (v1 headline) · v2-freeze-b19eddb4 (batch 2 blind test).", 7.0, 5.6, 5.73, 0.8, { fontSize: 12, color: HEX.muted });
    s.addNotes("Backup slide for reproducibility questions. Source: Final_delivery/README.md and report §8.");
  }

  await pres.writeFile({ fileName: OUT });
  if (process.env.PPTX_APPLY_THEME) {
    const { applyTheme } = require(process.env.PPTX_APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote " + OUT);
}

build().catch((e) => { console.error(e); process.exit(1); });
