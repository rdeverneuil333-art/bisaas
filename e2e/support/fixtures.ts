import { APIRequestContext, request as apiRequest, test as base, expect, Page } from "@playwright/test";
import { API_URL } from "../playwright.config";

export const PASSWORD = process.env.E2E_PASSWORD ?? "CCPulse123!";
export const USERS = {
  admin: "admin@ccpulse.io",
  supervisor: "super@ccpulse.io",
  analyst: "analyst@ccpulse.io",
  viewer: "viewer@ccpulse.io",
} as const;

export const authFile = (role: keyof typeof USERS) => `.auth/${role}.json`;

const apiOrigin = new URL(API_URL).origin;

/**
 * Collects problems the user would not necessarily see: uncaught page errors and
 * API responses with a 5xx status. Tests fail on these unless they opt out.
 */
type Problems = { pageErrors: string[]; serverErrors: string[] };

export const test = base.extend<{ problems: Problems }>({
  problems: [
    async ({ page }, use) => {
      const problems: Problems = { pageErrors: [], serverErrors: [] };
      page.on("pageerror", (e) => problems.pageErrors.push(e.message));
      page.on("response", (r) => {
        if (r.url().startsWith(apiOrigin) && r.status() >= 500) {
          problems.serverErrors.push(`${r.status()} ${r.request().method()} ${r.url()}`);
        }
      });
      await use(problems);
      expect(problems.pageErrors, "uncaught errors in the page").toEqual([]);
      expect(problems.serverErrors, "API 5xx responses").toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };

export async function loginViaUi(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Main content area, excluding the sidebar and top bar. */
export const main = (page: Page) => page.locator("main");

/** The page title shown in the top bar (the only h1 on app pages). */
export const pageTitle = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true });

/** API client signed in as a seeded user, for test setup and clean-up only. */
export async function apiAs(role: keyof typeof USERS): Promise<APIRequestContext> {
  const anon = await apiRequest.newContext();
  const res = await anon.post(`${API_URL}/auth/login`, { data: { email: USERS[role], password: PASSWORD } });
  expect(res.ok(), `API login as ${role} failed: ${res.status()}`).toBeTruthy();
  const { access_token } = await res.json();
  await anon.dispose();
  return apiRequest.newContext({
    baseURL: `${API_URL}/`,
    extraHTTPHeaders: { Authorization: `Bearer ${access_token}` },
  });
}
