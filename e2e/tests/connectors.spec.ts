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

test("Amazon Connect asks for all its credentials and saves nothing until they pass", async ({ page }) => {
  const name = `E2E connector ${Date.now()}`;
  await page.goto("/admin/connectors");
  await expect(main(page).getByText("Demo Aircall")).toBeVisible();
  await main(page).getByRole("button", { name: "Add Connector" }).click();
  await page.getByLabel("Select platform").selectOption("amazon_connect");
  for (const field of ["Access key ID", "Secret access key", "Region", "Instance ID"]) {
    await expect(page.getByLabel(field, { exact: true })).toBeVisible();
  }
  await page.getByLabel("Display name").fill(name);
  await page.getByLabel("Access key ID", { exact: true }).fill("AKIAEXAMPLE");
  await page.getByLabel("Secret access key", { exact: true }).fill("not-a-real-secret");
  await page.getByLabel("Region", { exact: true }).fill("eu-west-2");
  await page.getByRole("button", { name: "Test & Save" }).click();
  await expect(page.getByText("Enter Instance ID")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();

  // Nothing was saved.
  const api = await apiAs("admin");
  const { items } = await (await api.get("connectors")).json();
  await api.dispose();
  expect(items.map((c: { display_name: string }) => c.display_name)).not.toContain(name);
});
