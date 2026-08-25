import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";

const indexPath = new URL("../index.html", import.meta.url);
const resumePath = new URL("../assets/resume/Vivek_Grover_Data_AI_Resume.pdf", import.meta.url);
const resumeSourcePath = new URL("../assets/resume/Vivek_Grover_Data_AI_Resume.pages", import.meta.url);

const requiredSectionIds = [
  "profile",
  "about",
  "skills",
  "resume",
  "projects",
  "education",
  "contact",
];

const requiredProjectNames = [
  "End-to-End Big Data Pipeline",
  "Palmer Penguins Machine-Learning Classification",
  "Prescription Information Parser",
  "AutoFeatureSelector Tool",
  "Real Estate Price Prediction",
];

const requiredCredentials = [
  "Applied A.I. Solutions Development",
  "Bachelor of Computer Applications",
  "Enterprise Design Thinking Practitioner",
  "Accenture North America Data Analytics Job Simulation",
];

const forbiddenPublicPatterns = [
  /L4Y\s*3Y9/i,
  /\(437\)\s*315[-\s]*1555/i,
  /student\s*(number|id)\s*[:#]/i,
  /file:\/\//i,
  /\/Users\/vivekgrover/i,
];

function loadIndex() {
  assert.ok(existsSync(indexPath), "index.html must exist");
  return readFileSync(indexPath, "utf8");
}

test("portfolio exposes every rubric section", () => {
  const html = loadIndex();
  for (const id of requiredSectionIds) {
    assert.match(html, new RegExp(`id=["']${id}["']`), `missing #${id}`);
  }
  assert.equal((html.match(/<h1\b/gi) ?? []).length, 1, "page must contain exactly one h1");
  assert.match(html, /class=["'][^"']*skip-link/);
  assert.match(html, /<main\b[^>]*id=["']main-content["']/i);
});

test("portfolio includes verified projects and credentials", () => {
  const html = loadIndex();
  for (const name of [...requiredProjectNames, ...requiredCredentials]) {
    assert.ok(html.includes(name), `missing verified content: ${name}`);
  }
  assert.match(html, /1,067,371/);
  assert.match(html, /794,389/);
  assert.match(html, /Group project/);
});

test("navigation and public links use accessible markup", () => {
  const html = loadIndex();
  assert.match(html, /<button\b[^>]*aria-expanded=["']false["'][^>]*data-menu-button/i);
  assert.match(html, /href=["']assets\/resume\/Vivek_Grover_Data_AI_Resume\.pdf["']/);
  assert.match(html, /href=["']https:\/\/github\.com\/VivekGrovr["']/);
  assert.match(html, /href=["']https:\/\/linkedin\.com\/in\/grover-vivek\/?["']/);
  for (const tag of html.match(/<a\b[^>]*target=["']_blank["'][^>]*>/gi) ?? []) {
    assert.match(tag, /rel=["'][^"']*noopener[^"']*noreferrer[^"']*["']/i);
  }
});

test("public page excludes sensitive identifiers and local paths", () => {
  const html = loadIndex();
  for (const pattern of forbiddenPublicPatterns) {
    assert.doesNotMatch(html, pattern);
  }
});

test("downloadable resume exists", () => {
  assert.ok(existsSync(resumePath), "provided resume PDF must exist");
  assert.ok(existsSync(resumeSourcePath), "original Pages resume source must exist");
});
