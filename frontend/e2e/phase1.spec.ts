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
        name: "See what your spreadsheets are telling you.",
      })
    ).toBeVisible();
    await expect(page.getByText("Retail Sales (sample data)")).toBeVisible();

    await page.screenshot({
      path: "test-results/phase1-landing.png",
      fullPage: true,
    });

    await page.getByRole("link", { name: "Open Workspace" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(
      page.getByRole("heading", { name: "Welcome to Data Lens" })
    ).toBeVisible();

    // Dismiss one-time guided tour if shown
    const skipTour = page.getByRole("button", { name: "Skip tour" });
    if (await skipTour.isVisible()) {
      await skipTour.click();
    }

    // Verify backend health badge & session initialization
    await expect(page.getByText(/Built-in Mode|AI Mode/)).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText("Private Workspace").first()).toBeVisible({
      timeout: 10000,
    });

    // Verify sessionId persisted in sessionStorage
    const storedSessionId = await page.evaluate(() =>
      window.sessionStorage.getItem("datalens_session_id")
    );
    expect(storedSessionId).toBeTruthy();

    await page.screenshot({
      path: "test-results/phase1-overview-light.png",
      fullPage: true,
    });

    // Verify Command Palette (Ctrl+K)
    await page.keyboard.press("Control+k");
    await expect(page.getByPlaceholder("Search pages...")).toBeVisible();
    await page.keyboard.press("Escape");

    // Verify Dark Brown Theme toggle & Settings page
    await page.getByRole("button", { name: "Switch light or dark colors" }).click();
    await page.screenshot({
      path: "test-results/phase1-overview-dark.png",
      fullPage: true,
    });

    await page.getByRole("link", { name: "Settings" }).click();
    await expect(page).toHaveURL(/\/app\/settings$/);
    await expect(
      page.getByRole("heading", { name: "Settings" })
    ).toBeVisible();
    await expect(
      page.getByText("Workspace clears automatically at (your local time)")
    ).toBeVisible({
      timeout: 10000,
    });

    await page.screenshot({
      path: "test-results/phase1-settings-dark.png",
      fullPage: true,
    });

    // Toggle back to warm light mode and capture Settings in light mode
    await page.getByRole("button", { name: "Switch light or dark colors" }).click();
    await page.screenshot({
      path: "test-results/phase1-settings-light.png",
      fullPage: true,
    });

    // Verify mobile layout on landing page has no overflow
    await page.goto("/");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(200);
    const hasLandingOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(hasLandingOverflow).toBe(false);
    await page.screenshot({
      path: "test-results/phase1-landing-mobile.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
