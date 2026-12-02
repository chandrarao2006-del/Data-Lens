import { expect, test } from "@playwright/test";

test.describe("Phase 4b: Data Explorer Grid, Pivot Builder, Custom Charts & Exports", () => {
  test("browses grid, builds pivot table, renders custom chart with correlations, and verifies PNG/CSV buttons", async ({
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

    const csvText = [
      "Order_ID,Order_Date,Category,Region,Sales,Profit",
      "O1,2022-01-10,Technology,East,500.00,120.00",
      "O2,2022-01-15,Office Supplies,East,100.00,20.00",
      "O3,2022-02-05,Furniture,West,300.00,-30.00",
      "O4,2022-02-18,Technology,West,400.00,80.00",
      "O5,2022-03-02,Furniture,East,200.00,40.00",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "explorer_demo.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csvText, "utf-8"),
    });
    await page.getByRole("button", { name: "Check file" }).click();
    await page.getByRole("button", { name: "Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Understand Data" }).first().click();
    await expect(page).toHaveURL(/\/app\/explorer$/);

    // 1. View Rows Grid
    await page.getByRole("button", { name: "View Rows" }).click();
    await expect(page.getByText("Data Table")).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByText("5 matched row(s)")).toBeVisible();
    await page.getByLabel("Search rows").fill("Furniture");
    await expect(page.getByText("2 matched row(s)")).toBeVisible({
      timeout: 10000,
    });

    // 2. Summary Table (Pivot)
    await page.getByRole("button", { name: "Summary Table" }).click();
    await expect(page.getByText("Summary Table Builder")).toBeVisible();
    await page.locator("#pivot-row-dim").selectOption("Category");
    await page.locator("#pivot-col-dim").selectOption("Region");
    await page.locator("#pivot-agg").selectOption("sum");
    await page.locator("#pivot-metric").selectOption("Sales");
    await page.getByRole("button", { name: "Run Pivot" }).click();
    await expect(page.getByText("500").first()).toBeVisible({ timeout: 10000 });

    await page.screenshot({
      path: "test-results/phase4b-pivot.png",
      fullPage: true,
    });

    // 3. Build a Chart + Correlations + PNG/CSV controls
    await page.getByRole("button", { name: "Build a Chart" }).click();
    await expect(page.getByText("Custom Chart Builder")).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "What moves together" })
    ).toBeVisible({
      timeout: 10000,
    });
    await expect(page.getByRole("button", { name: "PNG" })).toBeVisible();
    await expect(page.getByRole("button", { name: "CSV" })).toBeVisible();

    await page.screenshot({
      path: "test-results/phase4b-custom-chart.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
