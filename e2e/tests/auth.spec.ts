import { request as apiRequest } from "@playwright/test";
import { API_URL } from "../playwright.config";
import { expect, loginViaUi, pageTitle, PASSWORD, test, USERS } from "../support/fixtures";
import { totp } from "../support/totp";

test.describe("login", () => {
  test("valid credentials open the executive overview", async ({ page }) => {
    await loginViaUi(page, USERS.admin);
    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(pageTitle(page, "Executive Overview")).toBeVisible();
  });

  test("wrong password shows an error and stays on login", async ({ page }) => {
    await loginViaUi(page, USERS.admin, "definitely-wrong-password");
    await expect(page.getByText("Invalid credentials. Please try again.")).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
  });

  test("protected pages redirect to login when signed out", async ({ page }) => {
    for (const path of ["/dashboard", "/dashboard/reports", "/admin/users"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/login/);
    }
  });

  test("sign out ends the session", async ({ page }) => {
    await loginViaUi(page, USERS.admin);
    await expect(page).toHaveURL(/\/dashboard$/);
    await page.getByRole("button", { name: "Log out" }).click();
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
  });
});

test.describe("multi-factor authentication", () => {
  const email = USERS.supervisor;
  let secret: string | null = null;

  test.afterAll(async () => {
    // Leave the seeded user as we found it: disable MFA through the API.
    if (!secret) return;
    const api = await apiRequest.newContext();
    try {
      const login = await (await api.post(`${API_URL}/auth/login`, { data: { email, password: PASSWORD } })).json();
      let access: string = login.access_token;
      if (login.mfa_required) {
        const res = await api.post(`${API_URL}/auth/mfa/challenge`, {
          data: { pre_auth_token: login.pre_auth_token, code: totp(secret, 1) },
        });
        access = (await res.json()).access_token;
      }
      const off = await api.post(`${API_URL}/auth/mfa/disable`, {
        headers: { Authorization: `Bearer ${access}` },
        data: { password: PASSWORD, code: totp(secret, -1) },
      });
      expect(off.ok(), `MFA cleanup failed: ${off.status()} ${await off.text()}`).toBeTruthy();
    } finally {
      await api.dispose();
    }
  });

  test("enrol with an authenticator code, then sign in through the MFA challenge", async ({ page }) => {
    await loginViaUi(page, email);
    await expect(page).toHaveURL(/\/dashboard$/);

    await page.goto("/dashboard/settings");
    await page.getByRole("button", { name: /set up|enable/i }).first().click();
    await expect(page).toHaveURL(/\/mfa-setup/);

    const secretEl = page.locator("p.font-mono");
    await expect(secretEl).toHaveText(/^[A-Z2-7]{16,}$/);
    secret = (await secretEl.innerText()).trim();

    await page.locator("#mfa-code").fill(totp(secret));
    await page.getByRole("button", { name: /verify|enable|confirm/i }).click();
    await expect(page).toHaveURL(/\/dashboard$/);

    await page.getByRole("button", { name: "Log out" }).click();
    await expect(page).toHaveURL(/\/login/);

    await loginViaUi(page, email);
    await expect(page).toHaveURL(/\/mfa-challenge/);
    // A wrong code keeps the user on the challenge page with an error.
    await page.locator("#mfa-challenge-code").fill(totp(secret) === "000000" ? "111111" : "000000");
    await page.getByRole("button", { name: /verify|continue|sign in/i }).click();
    await expect(page.getByText("Invalid code. Please try again.")).toBeVisible();
    await expect(page).toHaveURL(/\/mfa-challenge/);
    // Use the next time step so the code differs from the one used at enrolment
    // (the backend accepts one step either side).
    await page.locator("#mfa-challenge-code").fill(totp(secret, 1));
    await page.getByRole("button", { name: /verify|continue|sign in/i }).click();
    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(pageTitle(page, "Executive Overview")).toBeVisible();
  });
});
