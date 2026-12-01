import { expect, test } from "@playwright/test";

test.describe("Phase 3a: Profile & Capability Screenshots (Retail, HR, Messy)", () => {
  test("profiles retail file and captures capability + quality screenshot", async ({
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

    const retailRows = [
      "order_id,order_date,customer_id,category,price,review_score",
      ...Array.from({ length: 14 }, (_, idx) => {
        const day = String(idx + 1).padStart(2, "0");
        return `ORD-${idx + 1},2024-03-${day},CUST-${(idx % 4) + 1},Electronics,${120 + idx * 15},5`;
      }),
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "retail_orders.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(retailRows, "utf-8"),
    });

    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Inspect Profile & Quality" }).click();
    await expect(page).toHaveURL(/\/app\/explorer$/);
    await expect(page.getByText(/Sales & E-commerce \(\d+%\)/)).toBeVisible({
      timeout: 15000,
    });
    await expect(
      page.getByText("Sales & E-commerce KPIs (Order Volume, AOV, Pareto)")
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase3a-retail-profile.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });

  test("profiles HR dataset with zero e-commerce leakage and recomputes on mapping override", async ({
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

    const hrCsv = [
      "employee_id,hire_date,department,monthly_salary,tenure_years,attrition",
      "E101,2020-02-10,Engineering,9500,4,No",
      "E102,2019-06-15,Sales,6200,5,Yes",
      "E103,2021-09-01,Operations,5800,3,No",
      "E104,2022-01-20,Engineering,10200,2,No",
      "E105,2018-04-12,Sales,6400,6,Yes",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "hr_workforce.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(hrCsv, "utf-8"),
    });

    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Inspect Profile & Quality" }).click();
    await expect(page).toHaveURL(/\/app\/explorer$/);

    await expect(
      page.getByRole("heading", { name: "What can Data Lens do with this file?" })
    ).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/HR & Workforce \(\d+%\)/)).toBeVisible();
    await expect(page.getByText("Data Quality Score", { exact: true })).toBeVisible();
    await expect(page.getByText("Workforce & Attrition Analytics")).toBeVisible();

    await expect(
      page.getByText("Sales & E-commerce KPIs (Order Volume, AOV, Pareto)")
    ).toHaveCount(0);

    await page.screenshot({
      path: "test-results/phase3a-hr-profile.png",
      fullPage: true,
    });

    await page
      .getByLabel("Semantic role for monthly_salary")
      .selectOption("measure");
    await page
      .getByRole("button", { name: "Save Mapping & Recompute" })
      .click();
    await expect(
      page.getByText("Schema mapping saved and capabilities recomputed.")
    ).toBeVisible();

    expect(consoleErrors).toEqual([]);
  });

  test("profiles messy file and captures capability + quality screenshot", async ({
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

    const messyCsv = [
      "Regional Operations Export",
      "",
      "event_date;budget_cost;budget_cost;variance_pct;region",
      "03/04/2024;€1.234,56;$100.00;12.5%;North",
      "05/06/2024;€2.000,00;$200.00;5%;South",
      "07/08/2024;€1.500,00;N/A;10%;East",
      "Grand Total;€4.734,56;$300.00;27.5%;",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "messy_operations.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(messyCsv, "utf-8"),
    });

    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await expect(
      page.getByText("Ambiguous date format detected in event_date")
    ).toBeVisible({ timeout: 15000 });
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Inspect Profile & Quality" }).click();
    await expect(page).toHaveURL(/\/app\/explorer$/);
    await expect(
      page.getByRole("heading", { name: "What can Data Lens do with this file?" })
    ).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("Data Quality Score", { exact: true })).toBeVisible();
    await expect(
      page.getByText("Source file required automatic blank or duplicate header repair.")
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase3a-messy-profile.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
