const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const THEME = { name: "Patch Slip", headFontFace: "Arial", bodyFontFace: "Arial",
  colors: { dk1: "16181D", lt1: "FBFBF9", dk2: "5B616B", lt2: "EEF0EE", accent1: "E5482E", accent2: "12936F",
    accent3: "16181D", accent4: "8A9099", accent5: "F3C9BF", accent6: "C7E8DD", hlink: "E5482E", folHlink: "5B616B" } };
const INK = "16181D", MUTE = "5B616B", RED = "E5482E", GREEN = "12936F", TINT = "EEF0EE", BG = "FBFBF9";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({ title: "Cover", background: { color: BG }, objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.3, w: 11.5, h: 1.6, fontSize: 72, bold: true, color: C.text1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
  { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 4.1, w: 11.5, h: 1.2, fontSize: 26, color: C.text2, valign: "top", margin: 0 }, text: "" } },
]});
pres.defineSlideMaster({ title: "Statement", background: { color: BG }, slideNumber: { x: 12.3, y: 6.9, fontSize: 11, color: MUTE },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.9, y: 0.7, w: 11.5, h: 1.2, fontSize: 48, bold: true, color: C.text1, valign: "top", align: "left", margin: 0 }, text: "" } }]});

const T = (s, text, o) => s.addText(text, { isTextBox: true, margin: 0, fontFace: "Arial", ...o });
const dot = (s, x, y, d, color, name) => s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color }, objectName: name });

// 1 Cover
let s = pres.addSlide({ masterName: "Cover" });
s.addText("Patch Slip", { placeholder: "title" });
s.addText("A repair agent that has to prove its patch", { placeholder: "body" });
dot(s, 0.9, 1.55, 0.45, RED, "red dot"); dot(s, 1.5, 1.55, 0.45, GREEN, "green dot");
T(s, "Infer-a-Thon · Track 2 · Agentic Engineering", { x: 0.9, y: 6.6, w: 8, h: 0.4, fontSize: 14, color: MUTE });
s.addNotes("Hi, I'm Shlok, and this is Patch Slip, our Track 2 entry. It's a repair agent for real Python projects. The two dots are the whole story: red is a failing test, green is a passing one. Most coding agents stop the moment red turns green. Patch Slip doesn't. It has to prove a patch is safe before a human ever sees an Approve button. I'll show you why that matters, then a judge can break real code live and watch it get fixed.");

// 2 Problem
s = pres.addSlide({ masterName: "Statement" });
s.addText("Green tests are not proof", { placeholder: "title" });
dot(s, 0.9, 3.0, 1.4, RED, "failing"); T(s, "Bug reported", { x: 0.9, y: 4.6, w: 3, h: 0.5, fontSize: 20, color: MUTE });
s.addShape(pres.shapes.LINE, { x: 2.6, y: 3.7, w: 2.6, h: 0, line: { color: MUTE, width: 2, endArrowType: "triangle" } });
dot(s, 5.5, 3.0, 1.4, GREEN, "passing"); T(s, "Tests pass", { x: 5.5, y: 4.6, w: 3, h: 0.5, fontSize: 20, color: MUTE });
s.addShape(pres.shapes.LINE, { x: 7.2, y: 3.7, w: 2.6, h: 0, line: { color: MUTE, width: 2, endArrowType: "triangle" } });
T(s, "?", { x: 10.1, y: 2.75, w: 1.6, h: 1.9, fontSize: 110, bold: true, color: RED, align: "center", valign: "middle" });
T(s, "Safe to ship", { x: 9.8, y: 4.6, w: 3, h: 0.5, fontSize: 20, color: MUTE });
s.addNotes("Here's the problem. A bug comes in, someone writes a fix, and the tests go green. Everyone assumes it's safe to ship. But a patch can turn your red test green and quietly break a promise somewhere else in the codebase, a behavior other users depend on. That's the question mark. Today that judgment lives in a maintainer's head. Patch Slip makes it explicit, with evidence.");

// 3 The hold
s = pres.addSlide({ masterName: "Statement" });
s.addText("Fixed the bug. Broke a promise.", { placeholder: "title" });
const card = (x, fill, big, bigColor, label, name) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.4, w: 3.6, h: 3.2, fill: { color: fill }, line: { color: fill }, rectRadius: 0.12, objectName: name });
  T(s, big, { x: x + 0.4, y: 2.8, w: 2.8, h: 1.6, fontSize: 72, bold: true, color: bigColor });
  T(s, label, { x: x + 0.4, y: 4.4, w: 2.9, h: 0.9, fontSize: 18, color: INK, valign: "top" });
};
card(0.9, TINT, "4 / 4", GREEN, "tests for the request pass", "request tests");
card(4.85, TINT, "1", RED, "existing Click test now fails", "upstream test");
card(8.8, INK, "Hold", "FFFFFF", "", "decision");
T(s, "shown to a human, with both expectations", { x: 9.2, y: 4.4, w: 2.9, h: 0.9, fontSize: 18, color: "FFFFFF", valign: "top" });
T(s, "Click issue #1831", { x: 0.9, y: 6.0, w: 6, h: 0.4, fontSize: 14, color: MUTE });
s.addNotes("This is a real bug from Click, a Python library millions of people use, issue 1831. A user asked for less whitespace in command help. Our agent made the change and all four tests for that request passed. Then Patch Slip ran an existing upstream test, and it failed, because that test promises the exact blank line the user wanted removed. So Patch Slip held the patch and showed a maintainer both expectations side by side. Any agent that stops at green would have shipped a regression here.");

// 4 How it works
s = pres.addSlide({ masterName: "Statement" });
s.addText("LLM proposes. Verifier proves.", { placeholder: "title" });
const steps = [["Reproduce", "failing tests", RED], ["Rank", "SIE finds the code", INK], ["Propose", "LLM writes a patch", INK], ["Prove", "frozen tests, checksum", GREEN], ["Approve", "human, then a real PR", GREEN]];
steps.forEach(([h, b, c], i) => {
  const x = 0.9 + i * 2.45;
  dot(s, x, 2.9, 0.7, c, h + " marker");
  T(s, String(i + 1), { x, y: 2.9, w: 0.7, h: 0.7, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  T(s, h, { x, y: 3.9, w: 2.3, h: 0.6, fontSize: 26, bold: true, color: INK });
  T(s, b, { x, y: 4.55, w: 2.2, h: 0.9, fontSize: 16, color: MUTE, valign: "top" });
});
s.addNotes("Here's how it works. One: reproduce the failure in a disposable copy of the repository. Two: Superlinked's SIE ranks the code most related to that failure. Three: a language model plans with tools, it searches, reads source and proposes a patch. Four, the important part: Patch Slip runs the frozen tests, checks the test files haven't been touched, and runs a compatibility suite. If anything fails, the patch is rolled back and the agent can try again. Five: only then does a human approve, and approval opens a real pull request. The model is replaceable; the trust comes from the verifier.");

// 5 Live
s = pres.addSlide({ masterName: "Statement" });
s.addText("Live: break it", { placeholder: "title" });
T(s, "Pick any of 40 bugs.\nWatch it get fixed.", { x: 0.9, y: 2.4, w: 7.5, h: 2.4, fontSize: 40, bold: true, color: INK, valign: "top" });
T(s, "590", { x: 8.9, y: 2.3, w: 3.6, h: 1.6, fontSize: 96, bold: true, color: RED, align: "right" });
T(s, "Click tests catch each one", { x: 8.9, y: 3.95, w: 3.6, h: 0.5, fontSize: 18, color: MUTE, align: "right" });
T(s, "proofpatch-review.onrender.com", { x: 0.9, y: 6.2, w: 8, h: 0.4, fontSize: 16, color: MUTE });
s.addNotes("Now the live part. Pick any of these 40 one-line bugs, or I'll pick one at random. Patch Slip plants it in Click, and Click's own 590-test suite catches it. The agent is only told that tests fail, not where. Watch the trace: SIE ranks the code, the agent reads, proposes a patch, and the verifier runs the full suite. When it's verified, I approve it, and that opens a real pull request in our fork of Click with only the one-line repair. If the free model is rate-limited, I'll say so and show the pull request we recorded earlier.");

// 6 Numbers
s = pres.addSlide({ masterName: "Statement" });
s.addText("Measured, not claimed", { placeholder: "title" });
const stats = [["44 / 51", "runs reached the right decision", INK], ["0", "wrong verdicts", GREEN], ["0", "test edits accepted", GREEN], ["2", "bugs with nothing to revert, fixed", RED]];
const xs = [0.9, 5.0, 7.7, 10.4];
stats.forEach(([n, l, c], i) => {
  const x = xs[i];
  T(s, n, { x, y: 2.5, w: i ? 2.4 : 3.8, h: 1.4, fontSize: 64, bold: true, color: c });
  T(s, l, { x, y: 3.95, w: 2.4, h: 1.0, fontSize: 18, color: MUTE, valign: "top" });
});
T(s, "Free Gemini model, 5 real Click bugs, 3 repeats, two rounds", { x: 0.9, y: 6.2, w: 10, h: 0.4, fontSize: 14, color: MUTE });
s.addNotes("We measured, and we report what we got. Forty-four of fifty-one completed runs reached the right decision: a verified fix, or a hold on the conflicting patch. The other seven gave up and said so. Zero wrong verdicts, and the agent never got a test edit accepted. Two of the bugs never had a good version to roll back to; our older rule-based search gave up on both, and the agent wrote new fixes. All of this on a free model, on purpose, to show the safety doesn't depend on the model.");

// 7 SIE
s = pres.addSlide({ masterName: "Statement" });
s.addText("SIE in three places", { placeholder: "title" });
const sie = [["Rank", "right function first\n7 of 16 vs 5 of 16"], ["Extract", "test, frame, exception\ncited by log line"], ["Guard", "checks every message\nblocked an injected\nrm -rf /"]];
sie.forEach(([h, b], i) => {
  const x = 0.9 + i * 4.0;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.4, w: 3.6, h: 3.0, fill: { color: TINT }, line: { color: TINT }, rectRadius: 0.12, objectName: h + " card" });
  T(s, h, { x: x + 0.4, y: 2.75, w: 2.8, h: 0.8, fontSize: 36, bold: true, color: INK });
  T(s, b, { x: x + 0.4, y: 3.7, w: 2.9, h: 1.4, fontSize: 18, color: MUTE, valign: "top" });
});
s.addNotes("Superlinked's SIE does three jobs, all live. Ranking: on sixteen held-out questions it put the right function first seven times, against five for keyword search. Extraction: a small Qwen model pulls the failing test, frame and exception out of a raw CI log, and every field cites the log line it came from. Guard: every outgoing message is checked, and it blocked an injected rm -rf instruction. To be honest about one result: when the agent can search freely, repair success was the same with or without SIE ranking; SIE's value shows up when the agent only sees what retrieval gives it.");

// 8 Close
s = pres.addSlide({ masterName: "Cover" });
s.addText("It can say no", { placeholder: "title" });
s.addText("Fixes what it proves. Holds what conflicts.\nGives up when it doesn't know.", { placeholder: "body" });
dot(s, 0.9, 1.55, 0.45, RED, "red dot"); dot(s, 1.5, 1.55, 0.45, GREEN, "green dot");
T(s, "github.com/shloksangwan/patch-slip", { x: 0.9, y: 6.6, w: 8, h: 0.4, fontSize: 14, color: MUTE });
s.addNotes("Most coding agents are judged by how often they say fixed. Patch Slip is useful because it can say no. It fixes what it can prove, holds what conflicts, and gives up when it doesn't know. Real repository, real bugs, real tests, a real pull request, and a human approves every change. Thank you. I'm happy to plant another bug if you'd like to pick one.");

(async () => {
  const out = process.argv[2];
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
