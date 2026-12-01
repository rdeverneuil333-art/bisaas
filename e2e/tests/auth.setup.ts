import { test as setup, expect } from "@playwright/test";
import { authFile, loginViaUi, USERS } from "../support/fixtures";

// Signs in once per role through the real login form and saves the browser state,
// so other tests start authenticated without hitting the login endpoint again.
for (const role of ["admin", "viewer"] as const) {
  setup(`sign in as ${role}`, async ({ page }) => {
    await loginViaUi(page, USERS[role]);
    await expect(page).toHaveURL(/\/dashboard$/);
    await page.context().storageState({ path: authFile(role) });
  });
}
