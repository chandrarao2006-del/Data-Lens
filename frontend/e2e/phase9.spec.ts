import { expect, test } from "@playwright/test";

test.describe("Phase 9: Demo Presets & Multi-Table Robustness Flow", () => {
  test("loads Olist multi-table Demo data preset and inspects detected relationships", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => consoleErrors.push(err.message));

    await page.goto("/app/upload");
    await expect(page.getByText("Private Workspace").first()).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("Try a sample file")).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("Retail Sales (sample data)")).toBeVisible();

    await page.getByRole("button", { name: "Load Demo Dataset" }).first().click();
    await expect(page.getByText("Loaded 3 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.screenshot({
      path: "test-results/phase9-demo-upload.png",
      fullPage: true,
    });

    await page.getByRole("link", { name: "Connect Tables" }).click();
    await expect(page).toHaveURL(/\/app\/relationships$/);
    await expect(page.getByText(/order_id/).first()).toBeVisible({
      timeout: 15000,
    });

    await page.screenshot({
      path: "test-results/phase9-olist-relationships.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
