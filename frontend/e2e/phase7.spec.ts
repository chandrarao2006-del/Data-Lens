import { expect, test } from "@playwright/test";

test.describe("Phase 7: Forecasting & Entity Intelligence / ML Studio", () => {
  test("renders forecasting tournament chart + leaderboard and entity cohorts/RFM/K-Means", async ({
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

    // 14 months x customers so both Forecasting (min 6-12) and Entity/ML (>=10 rows) work cleanly
    const rows = ["customer_id,order_date,sales,quantity,segment_label"];
    const months = [
      "2022-01-15", "2022-02-15", "2022-03-15", "2022-04-15",
      "2022-05-15", "2022-06-15", "2022-07-15", "2022-08-15",
      "2022-09-15", "2022-10-15", "2022-11-15", "2022-12-15",
      "2023-01-15", "2023-02-15",
    ];
    months.forEach((dt, i) => {
      const cust = `C${(i % 6) + 1}`;
      const val = (i + 1) * 100;
      const qty = (i % 5) + 1;
      const seg = val >= 700 ? "High" : "Low";
      rows.push(`${cust},${dt},${val},${qty},${seg}`);
    });

    await page.locator('input[type="file"]').setInputFiles({
      name: "forecast_entities_demo.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(rows.join("\n"), "utf-8"),
    });
    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    // Forecasting Studio
    await page.getByRole("link", { name: "Forecasting" }).click();
    await expect(page).toHaveURL(/\/app\/forecasting$/);
    await expect(
      page.getByText("Model Accuracy Leaderboard (Holdout Evaluation)")
    ).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("Estimates, not guarantees").first()).toBeVisible();
    await expect(page.getByText("linear_trend").first()).toBeVisible();

    await page.screenshot({
      path: "test-results/phase7-forecasting.png",
      fullPage: true,
    });

    // Entity Intelligence & ML Studio
    await page.getByRole("link", { name: "Entity Intelligence" }).click();
    await expect(page).toHaveURL(/\/app\/entities$/);
    await expect(page.getByText("RFM Segmentation")).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("Monthly Cohort Retention")).toBeVisible();

    await page.screenshot({
      path: "test-results/phase7-entities.png",
      fullPage: true,
    });

    await page.getByRole("button", { name: /ML Studio/i }).click();
    await expect(
      page.getByText("Silhouette-Selected K-Means & 2D PCA")
    ).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/Chosen k =/)).toBeVisible({ timeout: 15000 });

    await page.screenshot({
      path: "test-results/phase7-ml.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
