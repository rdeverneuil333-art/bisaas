import { chromium } from "playwright";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const HTML = path.join(__dirname, "help-mockups.html");
const OUT_DIR = path.join(__dirname, "..", "frontend", "public", "help", "images");

const TARGETS = [
  "overview",
  "sidebar",
  "topbar-filters",
  "report-builder",
  "live-operations",
  "agents",
  "admin-connectors",
];

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await page.goto(`file:///${HTML.replace(/\\/g, "/")}`, { waitUntil: "load" });

  for (const id of TARGETS) {
    const locator = page.locator(`#${id}`);
    await locator.screenshot({ path: path.join(OUT_DIR, `${id}.png`) });
    console.log(`Saved ${id}.png`);
  }

  await browser.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
