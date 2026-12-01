import { expect, test } from "@playwright/test";

test.describe("Phase 2: Universal Upload, Validation & Preview", () => {
  test("uploads messy CSV with date ambiguity prompt, commits, previews, and lists on Overview", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => consoleErrors.push(err.message));

    await page.goto("/app/upload");
    await expect(
      page.getByRole("heading", { name: "Upload Dataset" })
    ).toBeVisible();
    await expect(page.getByText(/Session /).first()).toBeVisible({
      timeout: 15000,
    });

    const messyCsv = [
      "Quarterly Operations Export",
      "",
      "Order Date;Amount;Discount;Region",
      "03/04/2024;€1.234,56;12.5%;North",
      "05/06/2024;€2.000,00;5%;N/A",
      "Grand Total;€3.234,56;17.5%;",
    ].join("\n");

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: "messy_sales.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(messyCsv, "utf-8"),
    });

    await page.getByRole("button", { name: "Inspect & Validate" }).click();

    await expect(
      page.getByRole("heading", { name: "Confirm Parsing & Sheet Options" })
    ).toBeVisible({ timeout: 15000 });
    await expect(
      page.getByText("Ambiguous date format detected in Order Date")
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase2-inspect.png",
      fullPage: true,
    });

    await page.getByRole("button", { name: "Process & Load Data" }).click();

    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 20000,
    });
    await expect(page.getByText("12.50%")).toBeVisible();
    await expect(
      page.getByText("Automatic Normalization Change Log (Reversible)")
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase2-preview.png",
      fullPage: true,
    });

    await page.getByRole("link", { name: "Go to Overview" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(
      page.getByRole("heading", { name: "Session Datasets Ready" })
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "messy_sales" })
    ).toBeVisible();

    await page.screenshot({
      path: "test-results/phase2-overview-loaded.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
