import { expect, test } from "@playwright/test";

test.describe("Phase 3b: Cleaning Workbench & Exact Multi-Table Relationships", () => {
  test("previews, applies, and undoes cleaning in Explorer", async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => consoleErrors.push(err.message));

    await page.goto("/app/upload");
    await expect(page.getByText("Private Workspace").first()).toBeVisible({
      timeout: 15000,
    });

    const dirtyCsv = [
      "id,amount,category",
      "1,100,A",
      "1,100,A",
      "2,200,B",
      "3,300,A",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "dirty_clean_test.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(dirtyCsv, "utf-8"),
    });
    await page.getByRole("button", { name: "Check file" }).click();
    await page.getByRole("button", { name: "Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Understand Data" }).first().click();
    await expect(page).toHaveURL(/\/app\/explorer$/);
    await page.getByRole("button", { name: "Clean & Undo" }).click();

    await expect(
      page.getByRole("heading", { name: "Interactive Cleaning Workbench" })
    ).toBeVisible();

    await page.getByRole("button", { name: "Preview Impact" }).click();
    await expect(page.getByText("Rows: 4 → 3")).toBeVisible({
      timeout: 10000,
    });

    await page.getByRole("button", { name: "Apply Cleaning" }).click();
    await expect(page.getByText(/Applied cleaning step/)).toBeVisible({
      timeout: 10000,
    });

    await page.screenshot({
      path: "test-results/phase3b-cleaning.png",
      fullPage: true,
    });

    await page
      .getByRole("button", { name: "Undo Last Cleaning Step" })
      .click();
    await expect(
      page.getByText(/Reverted: Removed 1 duplicate row/)
    ).toBeVisible({ timeout: 10000 });

    expect(consoleErrors).toEqual([]);
  });

  test("detects 1:N relationship with exact DuckDB check and conserves totals on join", async ({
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

    const ordersCsv = [
      "order_id,customer_unique_id,order_total",
      "ORD-1,CU-1,100.0",
      "ORD-2,CU-2,250.0",
      "ORD-3,CU-1,150.0",
    ].join("\n");

    const paymentsCsv = [
      "order_id,payment_seq,payment_value",
      "ORD-1,1,60.0",
      "ORD-1,2,40.0",
      "ORD-2,1,250.0",
      "ORD-3,1,150.0",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles([
      {
        name: "orders.csv",
        mimeType: "text/csv",
        buffer: Buffer.from(ordersCsv, "utf-8"),
      },
      {
        name: "order_payments.csv",
        mimeType: "text/csv",
        buffer: Buffer.from(paymentsCsv, "utf-8"),
      },
    ]);

    await page.getByRole("button", { name: "Check file" }).click();
    await page.getByRole("button", { name: "Load Data" }).click();
    await expect(page.getByText("Loaded 2 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Connect Tables" }).click();
    await expect(page).toHaveURL(/\/app\/relationships$/);

    await expect(page.getByText("100% of values match (3 keys)")).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("Click to select").first()).toBeVisible();

    await page
      .getByRole("button", { name: "Combine Tables" })
      .click();
    await expect(page.getByText(/Created Combined Table:/)).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("Totals Stayed Accurate", { exact: true })).toBeVisible();

    await page.screenshot({
      path: "test-results/phase3b-relationships-join.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
