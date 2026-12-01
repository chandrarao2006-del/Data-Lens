import { expect, test } from "@playwright/test";

test.describe("Phase 6: Ask Data Lens Assistant", () => {
  test("answers questions in Built-in mode with inline chart, SQL drawer, and follow-ups", async ({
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
      "2023-01-05,Technology,East,120",
      "2023-01-12,Furniture,West,40",
      "2023-02-04,Technology,East,180",
      "2023-02-15,Office,West,60",
    ].join("\n");

    await page.locator('input[type="file"]').setInputFiles({
      name: "assistant_demo.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csvText, "utf-8"),
    });
    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "AI Assistant" }).click();
    await expect(page).toHaveURL(/\/app\/assistant$/);
    await expect(page.getByText("Built-in mode").first()).toBeVisible({
      timeout: 15000,
    });
    await expect(
      page.getByRole("button", { name: /Top 5 category by total sales/i })
    ).toBeVisible();

    const input = page.getByLabel("Ask a question about your data");
    await input.fill("Top 2 category by total sales");
    await page.getByRole("button", { name: "Ask" }).click();

    await expect(page.getByText(/Technology \(300/).first()).toBeVisible({
      timeout: 15000,
    });

    // Open SQL & QueryPlan drawer
    await page
      .getByRole("button", { name: /How this was calculated \(SQL & QueryPlan\)/i })
      .first()
      .click();
    await expect(page.getByText(/SELECT/i).first()).toBeVisible();

    // Follow-up inheriting metric_column=sales
    await input.fill("what about by region");
    await page.getByRole("button", { name: "Ask" }).click();
    await expect(page.getByText(/East \(300/).first()).toBeVisible({
      timeout: 15000,
    });

    await page.screenshot({
      path: "test-results/phase6-assistant.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
