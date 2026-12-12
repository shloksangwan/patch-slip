// Builds demo/patch-slip-finals.pptx. Run: NODE_PATH=<dir with pptxgenjs> SKILL=<pptx skill dir> node demo/build-deck.js out.pptx
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const INK = "16181D", MUTE = "4E5560", CORAL = "E5482E", GREEN = "12936F", TINT = "FFF3EE", CARD = "FFFFFF", SOFT = "FBE3DB";
const THEME = { name: "Patch Slip", headFontFace: "Arial", bodyFontFace: "Arial",
  colors: { dk1: INK, lt1: CARD, dk2: MUTE, lt2: TINT, accent1: CORAL, accent2: GREEN, accent3: INK, accent4: "8A9099",
    accent5: SOFT, accent6: "D3EFE5", hlink: CORAL, folHlink: MUTE } };
const SHOTS = path.join(__dirname, "shots");
// Head-to-head numbers come from the evaluation itself, so the deck cannot drift from the data.
const fs = require("fs");
const DUEL = ["head-to-head", "head-to-head-v1"].map(d => path.join(__dirname, "..", "evaluation", d, "summary.json")).find(f => fs.existsSync(f));
const duel = DUEL ? JSON.parse(fs.readFileSync(DUEL, "utf8")) : null;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
const C = pres.SchemeColor;

pres.defineSlideMaster({ title: "Cover", background: { color: CORAL }, objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.2, w: 6.4, h: 1.5, fontSize: 66, bold: true, color: "FFFFFF", valign: "bottom", align: "left", margin: 0 }, text: "" } },
  { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.9, w: 6.0, h: 1.4, fontSize: 24, color: "FFFFFF", valign: "top", align: "left", margin: 0 }, text: "" } },
]});
pres.defineSlideMaster({ title: "Content", background: { color: TINT }, slideNumber: { x: 12.45, y: 7.0, fontSize: 11, color: MUTE },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.8, y: 0.55, w: 11.7, h: 0.95, fontSize: 40, bold: true, color: C.text1, valign: "top", align: "left", margin: 0 }, text: "" } }]});

const T = (s, text, o) => s.addText(text, { isTextBox: true, margin: 0, fontFace: "Arial", color: INK, ...o });
const dot = (s, x, y, d, color, name) => s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color }, objectName: name });
const shadow = () => ({ type: "outer", color: "7A3A2A", blur: 14, offset: 3, angle: 90, opacity: 0.18 });
function shot(s, file, x, y, w, ratio, name) {
  const h = w / ratio;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x - 0.08, y: y - 0.08, w: w + 0.16, h: h + 0.16, fill: { color: CARD }, line: { color: CARD }, rectRadius: 0.1, shadow: shadow(), objectName: name + " frame" });
  s.addImage({ path: path.join(SHOTS, file), x, y, w, h, altText: name });
}
function points(s, items, x, y, w, size = 16) {
  const step = items.length > 3 ? 1.18 : 1.35;
  items.forEach(([head, body], i) => {
    const yy = y + i * step;
    dot(s, x, yy + 0.08, 0.2, i % 2 ? GREEN : CORAL, head + " marker");
    T(s, head, { x: x + 0.38, y: yy, w: w - 0.38, h: 0.4, fontSize: size + 4, bold: true });
    T(s, body, { x: x + 0.38, y: yy + 0.42, w: w - 0.38, h: 0.55, fontSize: size, color: MUTE, valign: "top" });
  });
}
const pill = (s, text, x, y, color) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 0.25 + text.length * 0.11, h: 0.36, fill: { color }, line: { color }, rectRadius: 0.18, objectName: text + " tag" });
  T(s, text, { x, y, w: 0.25 + text.length * 0.11, h: 0.36, fontSize: 13, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
};
const content = title => { const s = pres.addSlide({ masterName: "Content" }); s.addText(title, { placeholder: "title" }); return s; };

// 1 Cover
let s = pres.addSlide({ masterName: "Cover" });
s.addText("Patch Slip", { placeholder: "title" });
s.addText("A repair agent that has to prove its patch before a human sees Approve", { placeholder: "body" });
dot(s, 0.8, 1.35, 0.42, "FFFFFF", "white dot"); dot(s, 1.35, 1.35, 0.42, INK, "ink dot");
T(s, "Infer-a-Thon  ·  Track 2: Agentic Engineering  ·  Superlinked SIE", { x: 0.8, y: 6.65, w: 7.5, h: 0.4, fontSize: 14, color: "FFFFFF" });
shot(s, "inbox-hold.png", 7.6, 1.6, 5.1, 800 / 477, "Patch Slip inbox");
s.addNotes("Hi, I'm Shlok, and this is Patch Slip, our Track 2 entry. It's a repair agent for real Python projects. What you see on the right is the live product: an inbox of real regressions from Click, a library millions of developers use. Most coding agents stop the moment a red test turns green. Patch Slip doesn't. It has to prove a patch is safe before a human ever sees an Approve button. I'll show you why that matters, how it works, and then a judge can break real code live and watch it get fixed.");

// 2 Problem
s = content("Green tests are not proof");
dot(s, 0.9, 2.2, 1.2, CORAL, "failing"); T(s, "Bug reported", { x: 0.9, y: 3.55, w: 2.6, h: 0.4, fontSize: 18, bold: true });
s.addShape(pres.shapes.LINE, { x: 2.35, y: 2.8, w: 2.0, h: 0, line: { color: MUTE, width: 2, endArrowType: "triangle" } });
dot(s, 4.6, 2.2, 1.2, GREEN, "passing"); T(s, "Tests pass", { x: 4.6, y: 3.55, w: 2.6, h: 0.4, fontSize: 18, bold: true });
s.addShape(pres.shapes.LINE, { x: 6.05, y: 2.8, w: 2.0, h: 0, line: { color: MUTE, width: 2, endArrowType: "triangle" } });
T(s, "?", { x: 8.3, y: 1.9, w: 1.4, h: 1.7, fontSize: 100, bold: true, color: CORAL, align: "center", valign: "middle" });
T(s, "Safe to ship", { x: 8.2, y: 3.55, w: 2.6, h: 0.4, fontSize: 18, bold: true });
points(s, [["A patch can pass and still break a promise", "Behaviour other users rely on lives in tests the fix never touched"],
           ["Today that call lives in a maintainer's head", "Patch Slip makes it explicit, with evidence a reviewer can check"]], 0.9, 4.5, 11.5);
s.addNotes("Here's the problem. A bug comes in, someone writes a fix, the tests go green, and everyone assumes it's safe to ship. But a patch can turn your red test green and quietly break a promise somewhere else, a behaviour other users depend on, guarded by a test the fix never touched. Today that judgment lives in a maintainer's head. Patch Slip turns it into evidence a reviewer can check in seconds.");

// 2b Test first
s = content("CI was green. The bug was real.");
const flow = [["Issue", "A user reports a bug the suite never tested", CORAL], ["Test first", "The agent turns the issue into one new test", INK],
  ["Must fail", "Fails today by an assertion; every existing test still passes", INK], ["Frozen", "Checksummed. The agent cannot edit it again", GREEN],
  ["Prove", "The LLM repairs; the frozen test and the whole suite must pass", GREEN]];
flow.forEach(([h, b, c], i) => {
  const x = 0.8 + i * 2.42;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.95, w: 2.22, h: 2.6, fill: { color: CARD }, line: { color: CARD }, rectRadius: 0.12, shadow: shadow(), objectName: h + " step" });
  dot(s, x + 0.25, 2.2, 0.62, c, h + " step marker");
  T(s, String(i + 1), { x: x + 0.25, y: 2.2, w: 0.62, h: 0.62, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  T(s, h, { x: x + 0.25, y: 3.0, w: 1.9, h: 0.5, fontSize: 22, bold: true });
  T(s, b, { x: x + 0.25, y: 3.5, w: 1.85, h: 0.95, fontSize: 14, color: MUTE, valign: "top" });
});
points(s, [["A human approves the test and the fix together", "One hash covers both. The test is the spec of what the user meant"],
           ["The pull request ships both", "From then on your own CI guards that bug"]], 0.9, 4.95, 11.5);
s.addNotes("Last round a judge pointed out that teams already run a fixed test suite in CI. That's true, and it's exactly the gap: when a user reports a bug, CI was green. Nobody had written the test for it. So Patch Slip now writes the missing test first. The controller only accepts it if it fails on today's code by an assertion, or by a crash inside the library, while every existing test still passes. Then it's frozen, and the agent can't touch it again. Only then does the model repair the code, and the fix counts only when the frozen test and the whole suite pass. A human approves the test and the fix together, and the pull request ships both, so your own CI guards that bug from then on.");

// 3 Meet Patch Slip
s = content("A review desk for real regressions");
shot(s, "inbox-hold.png", 5.0, 1.85, 7.6, 800 / 477, "Inbox with Click issue 1831 held");
points(s, [["Real bugs, real history", "Five Click issues and PRs, plus bugs a judge plants live"],
           ["Every step traced", "Reproduce, rank, patch, verify, guard, review"],
           ["A decision with reasons", "Accept, Hold or Ask, each tied to a rule"],
           ["Live and open source", "proofpatch-review.onrender.com"]], 0.8, 1.95, 3.9, 15);
s.addNotes("This is the review desk. On the left, a work queue of real regressions from Click's history, each with its issue or pull request. In the middle, the failure exactly as the test printed it, and the run stages: load, reproduce, rank, patch, verify, guard, review. On the right, the decision and the rules behind it. Everything here is live; you can open it yourself at proofpatch-review dot onrender dot com, and the code is public on GitHub.");

// 4 The hold
s = content("Fixed the bug. Broke a promise.");
const card = (x, fill, big, bigColor, label, labelColor, name) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.95, w: 3.7, h: 2.7, fill: { color: fill }, line: { color: fill }, rectRadius: 0.12, shadow: shadow(), objectName: name });
  T(s, big, { x: x + 0.4, y: 2.25, w: 3.0, h: 1.35, fontSize: 66, bold: true, color: bigColor });
  T(s, label, { x: x + 0.4, y: 3.6, w: 3.0, h: 0.9, fontSize: 18, color: labelColor, valign: "top" });
};
card(0.8, CARD, "4 / 4", GREEN, "focused tests for the request pass", INK, "request tests");
card(4.8, CARD, "1", CORAL, "existing Click test now fails", INK, "upstream test");
card(8.8, INK, "Hold", "FFFFFF", "sent to a human with both expectations", "FFFFFF", "decision");
T(s, "Click issue #1831: a user asked for less whitespace in --help. The upstream suite promises that blank line.", { x: 0.8, y: 5.05, w: 11.7, h: 0.5, fontSize: 18, color: MUTE });
T(s, "Before: 269 passed   →   After: 268 passed, 1 failed", { x: 0.8, y: 5.65, w: 11.7, h: 0.5, fontSize: 18, bold: true, fontFace: "Courier New" });
s.addNotes("This is a real Click bug, issue 1831. A user asked for less whitespace in command help. The patch made the change and all four tests for that request passed. Then Patch Slip ran Click's existing upstream suite: 269 passing before, 268 passing and one failing after, because that test promises the exact blank line the user wanted removed. So Patch Slip held the patch and showed a maintainer both expectations side by side. Any agent that stops at green would have shipped a regression here.");

// 5 How it works
s = content("LLM proposes. Verifier proves.");
const steps = [["Reproduce", "Run the failing tests in a disposable copy", CORAL], ["Rank", "SIE reranks the code most related to the failure", INK],
  ["Propose", "LLM plans with tools and writes a patch", INK], ["Prove", "Frozen tests, checksum, compatibility suite", GREEN], ["Approve", "A human signs the exact patch hash", GREEN]];
steps.forEach(([h, b, c], i) => {
  const x = 0.8 + i * 2.42;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.95, w: 2.22, h: 2.6, fill: { color: CARD }, line: { color: CARD }, rectRadius: 0.12, shadow: shadow(), objectName: h + " card" });
  dot(s, x + 0.25, 2.2, 0.62, c, h + " marker");
  T(s, String(i + 1), { x: x + 0.25, y: 2.2, w: 0.62, h: 0.62, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  T(s, h, { x: x + 0.25, y: 3.0, w: 1.9, h: 0.5, fontSize: 22, bold: true });
  T(s, b, { x: x + 0.25, y: 3.5, w: 1.85, h: 0.95, fontSize: 14, color: MUTE, valign: "top" });
});
T(s, "Agent tools", { x: 0.8, y: 4.95, w: 3, h: 0.4, fontSize: 18, bold: true });
let px = 0.8;
["write_test", "search_code", "read_source", "history_diff", "propose_patch", "give_up"].forEach((t, i) => { pill(s, t, px, 5.45, i === 5 ? MUTE : i === 0 ? CORAL : INK); px += 0.45 + t.length * 0.11; });
T(s, "Fails a check? The patch is rolled back and the agent sees the test output. Any model with tool calling plugs in.", { x: 0.8, y: 6.1, w: 11.7, h: 0.5, fontSize: 16, color: MUTE });
s.addNotes("Here's the loop. One: reproduce the failure in a disposable copy. Two: Superlinked's SIE reranks the code most related to the failure. Three: a language model plans with five tools: it searches, reads source, compares history, proposes a patch, or gives up. Four, the important part: Patch Slip applies the patch, runs the frozen tests, checks the test files weren't touched, and runs the compatibility suite. If anything fails, the patch is rolled back and the agent sees why. Five: a human approves the exact patch hash. The model is replaceable; the trust comes from the verifier.");

// 6 Proof
s = content("Proof, not promises");
shot(s, "checks.png", 5.3, 1.85, 7.3, 1366 / 768, "Checks for a verified patch");
points(s, [["Frozen tests", "Same count before and after, files checksummed"],
           ["Compatibility suite", "Existing behaviour must still pass"],
           ["Upstream suite", "486 Click tests replayed for this patch hash"],
           ["Hard limits", "Only src/*.py editable; test edits refused"]], 0.8, 1.95, 4.2, 15);
s.addNotes("This is what proof means here. Every patch is checked four ways. The frozen regression tests must pass with the same test count, and the test files are checksummed so the agent can't edit them to cheat. A compatibility suite checks existing behaviour still holds. For historical cases, Click's own upstream suite is replayed for that exact patch hash, 486 tests here. And there are hard limits: the agent can only edit library source; every attempt to touch a test is refused and logged.");

// 7 Break it
s = content("Live: break it");
shot(s, "break-it.png", 5.0, 1.85, 7.6, 800 / 477, "Break it dialog");
points(s, [["40 vetted bugs", "One-line changes: flipped comparisons, swapped and/or, off-by-one"],
           ["Caught by 590 tests", "Click's own pytest suite, not ours"],
           ["The agent is not told where", "Only that tests fail; it has to find the line"]], 0.8, 1.95, 3.9, 15);
T(s, "proofpatch-review.onrender.com", { x: 0.8, y: 6.0, w: 4, h: 0.4, fontSize: 16, bold: true, color: CORAL });
s.addNotes("Now the live part. Pick any of these 40 one-line bugs, or I'll pick at random. Each was vetted so that Click's own 590-test suite catches it. Patch Slip plants it, and the agent is only told that tests fail, not where. Watch the trace: SIE ranks the code, the agent reads, proposes a patch, and the verifier runs the full suite. When it's verified, I approve it. If the free model is rate-limited, I'll say so and show the recorded run instead of waiting on a frozen screen.");

// 8 Real PR
s = content("Approval opens a real pull request");
shot(s, "pr-diff.png", 5.0, 1.85, 7.6, 800 / 478, "Pull request diff in the Click fork");
points(s, [["Only the repair", "The planted bug is its own commit; the PR shows one line"],
           ["Evidence in the PR", "Before and after test runs, model, hashes"],
           ["Safe by design", "Our fork only, never upstream; one PR per patch; daily cap"]], 0.8, 1.95, 3.9, 15);
s.addNotes("Approval isn't just a button. It opens a real pull request in our fork of Click. The planted bug is committed on its own base branch, so the pull request contains only the one-line repair, and its description carries the before and after test results, the model used and the audit hashes. It's safe by design: it refuses to open pull requests on the real Click repository, opens one per patch hash, and has a daily cap.");

// 9 Numbers
s = content("Measured, not claimed");
const stats = [["44 / 51", "agent runs reached the right decision", INK], ["0", "wrong verdicts", GREEN], ["0", "test edits accepted", GREEN], ["2", "bugs with nothing to revert, fixed", CORAL]];
[0.8, 4.9, 7.6, 10.3].forEach((x, i) => {
  const [n, l, c] = stats[i];
  T(s, n, { x, y: 1.9, w: i ? 2.4 : 3.8, h: 1.3, fontSize: 60, bold: true, color: c });
  T(s, l, { x, y: 3.2, w: 2.4, h: 0.8, fontSize: 16, color: MUTE, valign: "top" });
});
const rows = [["Case", "Bug", "Agent result"], ["#1925", "value-taking option reported as a switch", "11 / 11 verified"],
  ["#2236", "unreadable file, wrong permission message", "11 / 11 verified"], ["#2581", "non-ASCII completion names (no earlier fix)", "12 / 12 verified"],
  ["#1831", "help layout vs upstream promise", "6 / 6 held"], ["#2500", "empty default hidden (no earlier fix)", "4 / 11 verified, rest gave up"]];
s.addTable(rows.map((r, i) => r.map(t => ({ text: t, options: { bold: i === 0, color: i === 0 ? "FFFFFF" : INK, fill: { color: i === 0 ? INK : CARD } } }))),
  { x: 0.8, y: 4.2, w: 11.7, colW: [1.3, 6.6, 3.8], fontSize: 14, fontFace: "Arial", border: { type: "solid", color: TINT, pt: 1 }, rowH: 0.36 });
s.addNotes("We measured, and we report what we got. Across two rounds of three repeats on all five cases, using a free Gemini model on purpose, 44 of 51 completed runs reached the right decision: a verified fix, or a hold on the conflicting patch. The other seven gave up and said so. Zero wrong verdicts. Zero test edits accepted. Two bugs never had a good version to roll back to; our older rule-based search gave up on both, and the agent wrote new fixes. The hard one, issue 2500, is where a stronger model would help most.");

// 9b Head to head
if (duel) {
  const p = duel.table.patchslip, b = duel.table.baseline, n = p.cases;
  s = content("Same model. A different referee.");
  const big = [[String(p.wrong), "wrong fixes shipped by Patch Slip", GREEN], [String(b.wrong), "by the same model grading itself", CORAL],
               [p.intent_match + " / " + p.intent_checked, "agent tests that match the maintainers' own fix", INK]];
  [0.8, 4.9, 9.0].forEach((x, i) => {
    T(s, big[i][0], { x, y: 1.85, w: 3.6, h: 1.3, fontSize: 60, bold: true, color: big[i][2] });
    T(s, big[i][1], { x, y: 3.15, w: 3.5, h: 0.8, fontSize: 16, color: MUTE, valign: "top" });
  });
  const head = ["Outcome on " + n + " real Click bugs", "Patch Slip, test first", "Self-graded agent"];
  const body = [["Correct fix", p.correct, b.correct], ["Wrong fix shipped", p.wrong, b.wrong], ["Held for a human", p.held, b.held]];
  s.addTable([head, ...body.map(r => [r[0], r[1] + " / " + n, r[2] + " / " + n])].map((r, i) => r.map(t => ({ text: String(t), options: { bold: i === 0, color: i === 0 ? "FFFFFF" : INK, fill: { color: i === 0 ? INK : CARD } } }))),
    { x: 0.8, y: 4.2, w: 11.7, colW: [5.1, 3.3, 3.3], fontSize: 15, fontFace: "Arial", border: { type: "solid", color: TINT, pt: 1 }, rowH: 0.4 });
  T(s, "Bugs harvested from Click's history; scored on the maintainers' regression tests, which neither system saw. Same free model (" + ((duel.models || []).join(", ") || "gemini-3.5-flash-lite") + "), same tools, same issue text.",
    { x: 0.8, y: 5.95, w: 11.7, h: 0.7, fontSize: 13, color: MUTE, valign: "top" });
  s.addNotes("To test that properly, we harvested " + n + " real bugs from Click's history automatically. Each one has an issue, a green test suite, and the regression test the maintainers wrote with their fix, which we hold back. Then we ran the same free model twice: once as a normal coding agent that writes a test and a fix and grades itself, and once inside Patch Slip. The self-graded agent shipped " + b.wrong + " wrong fixes. Patch Slip shipped " + p.wrong + ". And the test Patch Slip wrote matched what the maintainers actually decided in " + p.intent_match + " of " + p.intent_checked + " cases. When it can't prove a fix, it holds and asks a human.");
}

// 10 SIE
s = content("Superlinked SIE in three places");
shot(s, "metrics.png", 6.0, 1.85, 6.6, 1366 / 768, "Retrieval metrics");
points(s, [["Rank", "Qwen3-Reranker: right function first 7 of 16 held-out questions, vs 5 for BM25"],
           ["Extract", "Qwen3.5-4B pulls test, frame and exception from a CI log, each cited by line"],
           ["Guard", "Qwen3Guard checks every outgoing message; blocked an injected rm -rf /"]], 0.8, 1.95, 4.9, 15);
T(s, "Honest note: with free search, repair success was equal with or without SIE ranking.", { x: 0.8, y: 6.0, w: 4.9, h: 0.8, fontSize: 14, color: MUTE, valign: "top" });
s.addNotes("SIE does three jobs, all live. Ranking: Qwen3-Reranker put the right function first on seven of sixteen held-out questions, against five for keyword search. Extraction: a small Qwen model pulls the failing test, frame and exception out of a raw CI log, and every field cites its log line. Guard: every outgoing message is checked, and it blocked an injected rm minus rf instruction. To be honest about one result: when the agent can search freely, repair success was the same with or without SIE ranking. SIE's ranking matters most when the agent only sees what retrieval gives it.");

// 11 Close
s = pres.addSlide({ masterName: "Cover" });
s.addText("It can say no", { placeholder: "title" });
s.addText("CI checks a fix. Patch Slip writes the test CI was missing, then a fix it can prove.", { placeholder: "body" });
dot(s, 0.8, 1.35, 0.42, "FFFFFF", "white dot"); dot(s, 1.35, 1.35, 0.42, INK, "ink dot");
T(s, "Try it: proofpatch-review.onrender.com\nCode: github.com/shloksangwan/patch-slip", { x: 0.8, y: 5.9, w: 6.5, h: 0.9, fontSize: 16, color: "FFFFFF" });
shot(s, "pr-body.png", 7.6, 1.6, 5.1, 800 / 478, "Pull request with evidence");
s.addNotes("CI checks a fix. Patch Slip writes the test CI was missing, then a fix it can prove. Most coding agents are judged by how often they say fixed. Patch Slip is useful because it can say no. It fixes what it can prove, holds what conflicts, and gives up when it doesn't know. Real repository, real bugs, real tests, a real pull request, and a human approves every change. Thank you. I'm happy to plant another bug if you'd like to pick one.");

(async () => {
  const out = process.argv[2];
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
