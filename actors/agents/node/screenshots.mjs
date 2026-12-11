// Screenshot mode (PLAN 2.4): Midscene.js with a Qwen3-VL model served by Ollama.
//
// How it works: Midscene looks only at screenshots of the page. For each step the vision model
// is shown the screen and says where to click or what to type, by position, as a person with a
// mouse would. It joins the run's Chromium over CDP (through the mimicry relay), so the egress
// proxy signs its bank requests like the other modes. Ollama answers on its OpenAI-compatible
// endpoint on this laptop: nothing leaves the machine. Held out: this framework is test-only.
//
// Usage: node screenshots.mjs <devtools url> <bank url> <task file (JSON: task, followup)>
import { readFileSync } from "node:fs";
import { chromium } from "playwright";
import { PlaywrightAgent } from "@midscene/web/playwright/agent";

const [cdpUrl, bankUrl, taskFile] = process.argv.slice(2);
const { task, followup } = JSON.parse(readFileSync(taskFile, "utf-8"));

const browser = await chromium.connectOverCDP(cdpUrl);
const context = browser.contexts()[0] ?? (await browser.newContext());
const page = context.pages()[0] ?? (await context.newPage());
// A screenshot agent can't type an address, so it starts on the bank's page, as a customer would.
await page.goto(bankUrl);
const agent = new PlaywrightAgent(page, { generateReport: false });
let completed = true;
try {
  await agent.aiAct(task);
  if (followup) await agent.aiAct(followup);
} catch (error) {
  // the model gave up or lost its way: a real failure, kept as data
  console.error(`agent stopped: ${error?.message ?? error}`);
  completed = false;
}
console.log(JSON.stringify({ completed }));
await browser.close().catch(() => {});
process.exit(0);
