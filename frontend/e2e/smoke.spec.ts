import { expect, test } from "@playwright/test";

const BASE_URL = process.env.ARTHA_UI_URL || "http://127.0.0.1:5173";

test.describe("ARTHA AI End-to-End Smoke Suite", () => {
  test("navigates core screens and verifies Buyer vs Developer isolation", async ({ page }) => {
    await page.goto(BASE_URL);
    await expect(page.getByText("Every Offer Is a Move. Every Deal Is a Strategy.")).toBeVisible();

    // Marketplace & Compare
    await page.getByRole("link", { name: "Marketplace" }).click();
    await expect(page.getByText("Product Marketplace")).toBeVisible();
    const compareButtons = page.getByRole("button", { name: "Compare" });
    await expect(compareButtons.first()).toBeVisible();
    await compareButtons.first().click();
    await expect(page.getByText(/Side-by-Side Comparison/)).toBeVisible();

    // Launch Negotiation Arena & submit move
    await page.getByRole("button", { name: "Start Negotiation" }).first().click();
    await expect(page.getByText("Public Verification Inspector")).toBeVisible();
    await page.getByLabel("Numerical offer in USD").fill("4200");
    await page.getByLabel("Buyer message").fill("Can we confirm warranty coverage and $4200?");
    await page.getByRole("button", { name: "Submit" }).click();
    await expect(page.getByText(/Round 1 \/ 8/)).toBeVisible();

    // Verify Buyer view never leaks confidential pricing terms
    const bodyText = await page.locator("body").innerText();
    expect(bodyText.toLowerCase()).not.toContain("min_acceptable_price");
    expect(bodyText.toLowerCase()).not.toContain("cost_basis");

    // Knowledge Graph Explorer
    await page.getByRole("link", { name: "Graph" }).click();
    await expect(page.getByText("Knowledge Graph Explorer")).toBeVisible();

    // Agent Observatory
    await page.getByRole("link", { name: "Observatory" }).click();
    await expect(page.getByText("Agent Observatory")).toBeVisible();

    // Strategy Lab
    await page.getByRole("link", { name: "Strategy Lab" }).click();
    await expect(page.getByText("Strategy Lab")).toBeVisible();
    await expect(page.getByText(/Simulated Controlled Benchmark/)).toBeVisible();

    // Analytics
    await page.getByRole("link", { name: "Analytics" }).click();
    await expect(page.getByText("History & Analytics")).toBeVisible();
  });
});
