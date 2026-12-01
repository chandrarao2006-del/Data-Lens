import { expect, test } from "@playwright/test";

test.describe("Phase 1: Landing Page & App Shell", () => {
  test("renders landing page and navigates to session-scoped app shell without console errors", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(err.message);
    });

    await page.goto("/");
    await expect(
      page.getByRole("heading", {
        name: "Turn Your Data Into Intelligent Decisions.",
      })
    ).toBeVisible();
    await expect(page.getByText("Demo data — illustrative preview")).toBeVisible();

    await page.screenshot({
      path: "test-results/phase1-landing.png",
      fullPage: true,
    });

    await page.getByRole("link", { name: "Explore Workspace" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(
      page.getByRole("heading", { name: "Ready to analyse your data" })
    ).toBeVisible();

    // Verify backend health badge & session initialization
    await expect(page.getByText(/Built-in Mode|AI Mode/)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText(/Session /).first()).toBeVisible({
      timeout: 10000,
    });

    // Verify sessionId persisted in sessionStorage
    const storedSessionId = await page.evaluate(() =>
      window.sessionStorage.getItem("datalens_session_id")
    );
    expect(storedSessionId).toBeTruthy();

    await page.screenshot({
      path: "test-results/phase1-overview-dark.png",
      fullPage: true,
    });

    // Verify Command Palette (Ctrl+K)
    await page.keyboard.press("Control+k");
    await expect(
      page.getByPlaceholder("Navigate to workspace page...")
    ).toBeVisible();
    await page.keyboard.press("Escape");

    // Verify Light Theme toggle & Settings page
    await page.getByRole("button", { name: "Toggle color theme" }).click();
    await page.getByRole("link", { name: "Settings" }).click();
    await expect(page).toHaveURL(/\/app\/settings$/);
    await expect(
      page.getByRole("heading", { name: "Session, AI & Privacy Controls" })
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase1-settings-light.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
