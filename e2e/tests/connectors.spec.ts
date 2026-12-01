import { apiAs, authFile, expect, main, test } from "../support/fixtures";

test.use({ storageState: authFile("admin") });

test("connectors page lists the demo connector and its actions", async ({ page }) => {
  await page.goto("/admin/connectors");
  await expect(main(page).getByRole("heading", { name: "Connector Management" })).toBeVisible();
  await expect(main(page).getByText("Demo Aircall")).toBeVisible();
  for (const action of ["Test Connection", "Edit", "Deactivate", "Sync Now", "Backfill"]) {
    await expect(main(page).getByRole("button", { name: action }).first()).toBeVisible();
  }
});

test("add connector offers only the implemented platforms", async ({ page }) => {
  await page.goto("/admin/connectors");
  await main(page).getByRole("button", { name: "Add Connector" }).click();
  const options = await page.getByLabel("Select platform").locator("option").allInnerTexts();
  expect(options).toEqual(["Aircall", "Amazon Connect"]);
  await page.getByRole("button", { name: "Cancel" }).click();
});

test("a failed Test & Save does not leave a connector behind", async ({ page }) => {
  // KNOWN BUG: the modal POSTs /connectors before testing, so a failed test still saves the
  // connector. Amazon Connect also cannot pass: the form only collects an "API key", while the
  // backend needs access key, secret, region and instance id. See admin/connectors/page.tsx.
  test.fail();
  const name = `E2E connector ${Date.now()}`;
  await page.goto("/admin/connectors");
  await main(page).getByRole("button", { name: "Add Connector" }).click();
  await page.getByLabel("Select platform").selectOption("amazon_connect");
  await page.getByLabel("Display name").fill(name);
  await page.getByLabel("API key").fill("not-a-real-key");
  await page.getByRole("button", { name: "Test & Save" }).click();
  await expect(page.getByText(/Missing instance_id/).first()).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.reload();
  await expect(main(page).getByText("Demo Aircall")).toBeVisible(); // list has loaded
  try {
    await expect(main(page).getByText(name)).toHaveCount(0);
  } finally {
    // Deactivate any orphan so it does not pile up across runs.
    const api = await apiAs("admin");
    const { items } = await (await api.get("connectors")).json();
    for (const c of items.filter((c: { display_name: string }) => c.display_name === name)) {
      await api.delete(`connectors/${c.connector_id}`);
    }
    await api.dispose();
  }
});
