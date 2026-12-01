import { authFile, expect, main, pageTitle, test } from "../support/fixtures";

test.use({ storageState: authFile("admin") });

test("executive overview loads KPIs and top agents", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(pageTitle(page, "Executive Overview")).toBeVisible();
  await expect(main(page).getByRole("heading", { name: "Top Agents" })).toBeVisible();
  await expect(main(page).getByText(/could not load|something went wrong/i)).toHaveCount(0);
});

test("live operations page loads all sections", async ({ page }) => {
  await page.goto("/dashboard/realtime");
  for (const name of ["Agents Right Now", "Inbound Right Now", "Performance Today", "Current Call Activity"]) {
    await expect(main(page).getByRole("heading", { name })).toBeVisible();
  }
});

test("wallboard loads with live connection and KPI tiles", async ({ page }) => {
  await page.goto("/wallboard");
  await expect(page.getByText("Live operations wallboard")).toBeVisible();
  // Connection badge: "Live" once the WebSocket is connected.
  await expect(page.getByText("Live", { exact: true })).toBeVisible();
  for (const label of ["Calls Today", "Active Now", "Abandon Rate", "Avg Handle Time", "SLA Today", "Agents Available"]) {
    await expect(page.getByText(label, { exact: true })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: /recent interactions/i })).toBeVisible();
});

for (const [path, heading] of [
  ["/dashboard/agents", "Agent Performance"],
  ["/dashboard/queues", "Queue Performance"],
  ["/dashboard/dashboard-builder", "Dashboard Builder"],
] as const) {
  test(`${heading} page loads`, async ({ page }) => {
    await page.goto(path);
    await expect(pageTitle(page, heading)).toBeVisible();
    await expect(main(page)).not.toBeEmpty();
  });
}
