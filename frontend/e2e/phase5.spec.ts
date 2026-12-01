import { expect, test } from "@playwright/test";

test.describe("Phase 5: Period Comparisons, Pareto & Smart Insights", () => {
  test("displays hand-computed period delta, Pareto 80/20, driver associations, and insights", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => consoleErrors.push(err.message));

    await page.goto("/app/upload");
    await expect(page.getByText(/Session /).first()).toBeVisible({
      timeout: 15000,
    });

    const csvText = [
      "order_date,category,region,sales",
      "2023-01-05,Technology,East,80",
      "2023-01-12,Furniture,West,20",
      "2023-02-04,Technology,East,140",
      "2023-02-15,Furniture,West,10",
      "2023-02-20,Office,South,0",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "compare_demo.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csvText, "utf-8"),
    });
    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Analytics" }).click();
    await expect(page).toHaveURL(/\/app\/analytics$/);

    await page
      .getByRole("button", { name: "Period Comparisons & Pareto" })
      .click();
    await expect(page.getByText("Period-over-Period Comparison")).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("+50.00%")).toBeVisible();
    await expect(page.getByText("1 top segment(s) contribute 88.0% of total.")).toBeVisible();
    await expect(page.getByText(/associated with/).first()).toBeVisible();

    await page.screenshot({
      path: "test-results/phase5-comparisons.png",
      fullPage: true,
    });

    await page.getByRole("button", { name: "Smart Insights" }).click();
    await expect(page.getByText(/Smart Insights \(/)).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText(/Evidence:/).first()).toBeVisible();

    await page.screenshot({
      path: "test-results/phase5-insights.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
