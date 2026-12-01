import fs from "node:fs";
import { expect, test } from "@playwright/test";

test.describe("Phase 8: Reports (PDF & CSV) & Responsive Polish", () => {
  test("previews report, downloads valid PDF, and checks mobile responsive layout", async ({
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

    const rows = ["order_date,category,sales"];
    for (let m = 1; m <= 8; m++) {
      rows.push(`2023-0${m}-15,Electronics,${m * 150}`);
    }

    await page.locator('input[type="file"]').setInputFiles({
      name: "reports_demo.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(rows.join("\n"), "utf-8"),
    });
    await page.getByRole("button", { name: "Inspect & Validate" }).click();
    await page.getByRole("button", { name: "Process & Load Data" }).click();
    await expect(page.getByText("Loaded 1 Table(s)")).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole("link", { name: "Reports" }).click();
    await expect(page).toHaveURL(/\/app\/reports$/);
    await expect(page.getByText("Report Preview: reports_demo")).toBeVisible({
      timeout: 15000,
    });

    // Verify real PDF download produces %PDF- bytes
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Download Executive PDF Report" }).click(),
    ]);
    expect(download.suggestedFilename()).toContain(".pdf");
    const dlPath = await download.path();
    expect(dlPath).toBeTruthy();
    if (dlPath) {
      const header = fs.readFileSync(dlPath).subarray(0, 5).toString("ascii");
      expect(header).toBe("%PDF-");
    }

    await page.screenshot({
      path: "test-results/phase8-reports.png",
      fullPage: true,
    });

    // Check responsive mobile layout has no horizontal page overflow
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(200);
    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(hasOverflow).toBe(false);

    await page.screenshot({
      path: "test-results/phase8-reports-mobile.png",
      fullPage: true,
    });

    expect(consoleErrors).toEqual([]);
  });
});
