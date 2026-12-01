import { expect, test } from "@playwright/test";

test.describe("Phase 4a: Adaptive KPIs, Global Filters & Audit Popovers", () => {
  test("computes exact KPIs/charts, shows How this was calculated popover, and updates on filter change", async ({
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
      "Order_ID,Order_Date,Category,Region,Sales,Profit",
      "O1,2022-01-10,Technology,East,500.00,120.00",
      "O1,2022-01-10,Office Supplies,East,100.00,20.00",
      "O2,2022-02-05,Furniture,West,300.00,-30.00",
      "O3,2022-02-18,Technology,West,400.00,80.00",
      "O4,2022-03-02,Furniture,East,200.00,40.00",
      "O5,2022-03-20,Office Supplies,South,150.00,30.00",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "mini_superstore.csv",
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

    // Verify dataset's own max date is used as Latest
    await expect(page.getByText("Latest in dataset:")).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("2022-03-20")).toBeVisible();

    // Verify hand-computed unfiltered KPIs
    await expect(page.getByText("Total Sales")).toBeVisible();
    await expect(page.getByText("1,650.00")).toBeVisible();
    await expect(page.getByText("Total Profit")).toBeVisible();
    await expect(page.getByText("260.00")).toBeVisible();

    await page.screenshot({
      path: "test-results/phase4a-analytics.png",
      fullPage: true,
    });

    // Apply global Region + Date filter -> only Row 5 (200.00 Sales, 40.00 Profit) matches
    await page.getByLabel("Filter by Region").selectOption("East");
    await page.locator("#filter-date-start").fill("2022-02-01");

    await expect(page.getByText("1 / 6 rows")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("200.00").first()).toBeVisible();
    await expect(page.getByText("40.00")).toBeVisible();

    // Open "How this was calculated" popover on Total Sales card
    const totalSalesCard = page.locator("div").filter({ hasText: /^Total Sales/ }).first();
    await totalSalesCard
      .getByRole("button", { name: "How this was calculated" })
      .first()
      .click();
    await expect(
      page.getByRole("dialog", { name: "Calculation audit for Total Sales" })
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase4a-filtered-popover.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
