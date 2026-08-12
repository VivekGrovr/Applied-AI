import assert from "node:assert/strict";
import { access } from "node:fs/promises";
import test from "node:test";

async function render() {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: worker } = await import(workerUrl.href);

  return worker.fetch(
    new Request("http://localhost/", {
      headers: { accept: "text/html" },
    }),
    {
      ASSETS: {
        fetch: async () => new Response("Not found", { status: 404 }),
      },
    },
    {
      waitUntil() {},
      passThroughOnException() {},
    },
  );
}

test("server-renders the portfolio shell", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  assert.match(response.headers.get("content-type") ?? "", /^text\/html\b/i);

  const html = await response.text();
  assert.match(html, /<title>Vivek Grover \| Applied AI Portfolio<\/title>/i);
  assert.match(html, /<iframe[^>]+src="\/portfolio\.html"/i);
  assert.match(html, /title="Vivek Grover Applied AI Portfolio"/i);
  assert.doesNotMatch(html, /codex-preview|Your site is taking shape/i);
});

test("packages the portfolio and resume as public assets", async () => {
  await Promise.all([
    access(new URL("../public/portfolio.html", import.meta.url)),
    access(
      new URL(
        "../public/assets/resume/Vivek_Grover_Data_AI_Resume.pdf",
        import.meta.url,
      ),
    ),
    access(
      new URL(
        "../public/assets/resume/Vivek_Grover_Data_AI_Resume.pages",
        import.meta.url,
      ),
    ),
  ]);
});
