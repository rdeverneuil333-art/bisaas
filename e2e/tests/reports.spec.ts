import { readFileSync } from "fs";
import { Page } from "@playwright/test";
import { authFile, expect, main, pageTitle, test } from "../support/fixtures";

test.use({ storageState: authFile("admin") });

type Format = "csv" | "xlsx" | "pdf";

async function startFromTemplate(page: Page, template: string, name: string) {
  await page.goto("/dashboard/reports");
  await expect(pageTitle(page, "Report Builder")).toBeVisible();
  await main(page).getByRole("button", { name: new RegExp(template) }).click();
  await expect(page.getByText(`Loaded template: ${template}`)).toBeVisible();
  await page.getByLabel("Report name").fill(name);
}

async function exportAndCheck(page: Page, name: string, format: Format) {
  const downloadPromise = page.waitForEvent("download", { timeout: 20_000 });
  await main(page).getByRole("button", { name: format.toUpperCase(), exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(`${name}.${format}`);
  const file = readFileSync(await download.path());
  expect(file.length).toBeGreaterThan(0);
  if (format === "csv") expect(file.toString("utf8").split("\n")[0]).toContain(",");
  if (format === "xlsx") expect(file.subarray(0, 2).toString()).toBe("PK");
  if (format === "pdf") expect(file.subarray(0, 4).toString()).toBe("%PDF");
}

async function deleteReport(page: Page, name: string) {
  await main(page).getByRole("button", { name: `Delete report ${name}` }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("Report deleted.")).toBeVisible();
  await expect(main(page).getByRole("button", { name, exact: true })).toHaveCount(0);
}

test("create, save, run, export and delete a report", async ({ page }) => {
  const name = `E2E agent report ${Date.now()}`;
  await startFromTemplate(page, "Agent Performance Scorecard", name);

  await main(page).getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Report saved.")).toBeVisible();
  await expect(main(page).getByRole("button", { name, exact: true })).toBeVisible();

  await main(page).getByRole("button", { name: "Run Report" }).first().click();
  await expect(page.getByText("Report preview ready.")).toBeVisible();
  await expect(main(page).locator("table").first()).toBeVisible();

  for (const format of ["csv", "xlsx", "pdf"] as const) {
    await exportAndCheck(page, name, format);
  }

  // The saved report survives a reload and can be opened again.
  await page.reload();
  await main(page).getByRole("button", { name, exact: true }).click();
  await expect(page.getByLabel("Report name")).toHaveValue(name);

  await deleteReport(page, name);
});

test.describe("report grouped by date", () => {
  // Daily Operations Summary groups by date.
  test("exports to CSV", async ({ page }) => {
    const name = `E2E daily csv ${Date.now()}`;
    await startFromTemplate(page, "Daily Operations Summary", name);
    await exportAndCheck(page, name, "csv");
    await deleteReport(page, name);
  });

  for (const format of ["xlsx", "pdf"] as const) {
    test(`exports to ${format.toUpperCase()}`, async ({ page }) => {
      // KNOWN BUG: GET /reports/{id}/export returns 500 for date-grouped rows.
      // XLSX: openpyxl rejects timezone-aware datetimes. PDF: json.dumps() cannot serialise datetime.
      // Both in backend/app/services/report_service.py. Remove when fixed.
      test.fail();
      const name = `E2E daily ${format} ${Date.now()}`;
      await startFromTemplate(page, "Daily Operations Summary", name);
      try {
        await exportAndCheck(page, name, format);
      } finally {
        await deleteReport(page, name);
      }
    });
  }
});
