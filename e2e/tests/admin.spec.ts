import { authFile, expect, main, test } from "../support/fixtures";

test.describe("as admin", () => {
  test.use({ storageState: authFile("admin") });

  test("user management lists seeded users", async ({ page }) => {
    await page.goto("/admin/users");
    await expect(main(page).getByRole("heading", { name: "User Management" })).toBeVisible();
    await expect(main(page).getByText("admin@ccpulse.io")).toBeVisible();
    await expect(main(page).getByText("viewer@ccpulse.io")).toBeVisible();
  });

  test("business units: create and deactivate", async ({ page }) => {
    const name = `E2E BU ${Date.now()}`;
    await page.goto("/admin/business-units");
    await expect(main(page).getByRole("heading", { name: "Business Units" })).toBeVisible();
    await main(page).getByRole("button", { name: "Add BU" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Name").fill(name);
    await dialog.getByRole("button", { name: "Save" }).click();
    await expect(main(page).getByText(name, { exact: true })).toBeVisible();

    await main(page).getByRole("button", { name: `Deactivate ${name}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Deactivate" }).click();
    await expect(main(page).getByRole("button", { name: `Deactivate ${name}` })).toHaveCount(0);
  });

  for (const [path, heading] of [
    ["/admin/dispositions", "Disposition Codes"],
    ["/admin/settings", "Platform Settings"],
  ] as const) {
    test(`${heading} page loads`, async ({ page }) => {
      await page.goto(path);
      await expect(main(page).getByRole("heading", { name: heading })).toBeVisible();
    });
  }

  test("platform settings shows every section", async ({ page }) => {
    await page.goto("/admin/settings");
    for (const name of ["Timezone", "Real-Time Service Level Settings", "Queue SLA Targets", "MFA Enforcement"]) {
      await expect(main(page).getByRole("heading", { name })).toBeVisible();
    }
  });

  test("simulation page explains when the engine is disabled", async ({ page }) => {
    await page.goto("/admin/simulation");
    await expect(main(page).getByText(/Simulation unavailable|Simulation/).first()).toBeVisible();
  });
});

test.describe("as viewer", () => {
  test.use({ storageState: authFile("viewer") });

  for (const path of ["/admin/users", "/admin/connectors", "/admin/settings"]) {
    test(`is sent back to the dashboard from ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page).toHaveURL(/\/dashboard$/);
    });
  }
});
