import { authFile, expect, main, test } from "../support/fixtures";

test.use({ storageState: authFile("admin") });

// Runs without any AI provider key: the page must render and explain the missing setup.
test("AI assistant renders and reports a missing provider clearly", async ({ page, problems }) => {
  await page.goto("/dashboard/ai-query");
  await expect(main(page).getByRole("heading", { name: "AI Assistant" }).first()).toBeVisible();
  const box = page.getByLabel("Ask a question about contact centre performance");
  await expect(box).toBeVisible();

  if (process.env.E2E_AI_CONFIGURED) return;
  await box.fill("How many calls did we answer yesterday?");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.getByLabel("Chat messages").getByText(/No AI provider configured/)).toBeVisible();
  // The backend answers an unconfigured provider with 502; that is the expected response here.
  problems.serverErrors = problems.serverErrors.filter((e) => !/^502 POST .*\/ai\/query$/.test(e));
});
