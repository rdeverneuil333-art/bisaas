/**
 * Capture help guide screenshots from a running CCPulse instance.
 * Usage: node scripts/capture-help-screenshots.mjs
 * Requires: npx playwright install chromium (first run)
 */
import { chromium } from "playwright";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.join(__dirname, "..", "frontend", "public", "help", "images");
const BASE = process.env.HELP_SCREENSHOT_BASE_URL ?? "http://localhost:3000";
const EMAIL = process.env.HELP_SCREENSHOT_EMAIL ?? "admin@ccpulse.io";
const PASSWORD = process.env.HELP_SCREENSHOT_PASSWORD ?? "CCPulse123!";

const SHOTS = [
  { name: "login", path: "/login", fullPage: false, auth: false },
  { name: "overview", path: "/dashboard", fullPage: false, auth: true },
  { name: "topbar-filters", path: "/dashboard", fullPage: false, auth: true, clip: { x: 0, y: 0, width: 1280, height: 200 } },
  { name: "sidebar", path: "/dashboard", fullPage: false, auth: true, clip: { x: 0, y: 0, width: 280, height: 900 } },
  { name: "report-builder", path: "/dashboard/reports", fullPage: true, auth: true },
  { name: "live-operations", path: "/dashboard/realtime", fullPage: true, auth: true },
  { name: "agents", path: "/dashboard/agents", fullPage: false, auth: true },
  { name: "admin-connectors", path: "/admin/connectors", fullPage: false, auth: true },
];

const API = process.env.HELP_SCREENSHOT_API_URL ?? "http://localhost:8000/api/v1";

async function login(page) {
  const response = await page.request.post(`${API}/auth/login`, {
    data: { email: EMAIL, password: PASSWORD },
  });
  if (!response.ok()) {
    throw new Error(`Login failed: ${response.status()} ${await response.text()}`);
  }
  const data = await response.json();
  if (data.mfa_required) {
    throw new Error("MFA required for screenshot account — use a non-MFA admin account.");
  }
  const authState = {
    state: {
      user: data.user,
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
    },
    version: 0,
  };
  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await page.evaluate(
    ({ token, authState }) => {
      document.cookie = `ccaas_access_token=${encodeURIComponent(token)}; path=/; max-age=604800; SameSite=Lax`;
      localStorage.setItem("ccaas-auth", JSON.stringify(authState));
    },
    { token: data.access_token, authState }
  );
  await page.goto(`${BASE}/dashboard`, { waitUntil: "networkidle", timeout: 60000 });
  await page.waitForTimeout(2000);
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  let loggedIn = false;

  for (const shot of SHOTS) {
    try {
      if (shot.auth && !loggedIn) {
        await login(page);
        loggedIn = true;
      }
      await page.goto(`${BASE}${shot.path}`, { waitUntil: "networkidle", timeout: 60000 });
      await page.waitForTimeout(shot.auth ? 2500 : 1000);
      const file = path.join(OUT_DIR, `${shot.name}.png`);
      if (shot.clip) {
        await page.screenshot({ path: file, clip: shot.clip });
      } else {
        await page.screenshot({ path: file, fullPage: Boolean(shot.fullPage) });
      }
      console.log(`Saved ${shot.name}.png`);
    } catch (err) {
      console.error(`Failed ${shot.name}:`, err.message);
    }
  }

  await browser.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
