import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

const BASE_URL = "http://127.0.0.1:5173";

test.describe("ARTHA AI End-to-End Smoke Suite", () => {
  test("opens the mobile menu from the keyboard", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(BASE_URL);
    await page.getByLabel("Toggle navigation menu").press("Enter");
    await page.getByRole("link", { name: "Marketplace", exact: true }).press("Enter");
    await expect(page.getByText("Product Marketplace")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  });
  test("navigates core screens and verifies Buyer vs Developer isolation", async ({ page }) => {
    await page.goto(BASE_URL);
    await expect(page.getByText("Every Offer Is a Move. Every Deal Is a Strategy.")).toBeVisible();
    await page.getByRole("link", { name: "Sign in", exact: true }).click();
    await page.getByRole("button", { name: "Create buyer account" }).click();
    await page.getByLabel("Username").fill(randomUUID());
    await page.getByLabel("Password").fill(randomUUID());
    await page.getByRole("button", { name: "Create buyer account" }).click();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

    // Verify authenticated session persists across full page reload
    await page.reload();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

    // Marketplace & Compare
    await page.getByRole("link", { name: "Marketplace", exact: true }).click();
    await expect(page.getByText("Product Marketplace")).toBeVisible();
    const compareButtons = page.getByRole("button", { name: "Compare" });
    await expect(compareButtons.first()).toBeVisible();
    await compareButtons.first().click();
    await expect(page.getByText(/Side-by-Side Comparison/)).toBeVisible();

    // Launch Negotiation Arena & submit move
    await page.getByRole("button", { name: "Start Negotiation" }).first().click();
    await expect(page.getByText("Public Product Evidence")).toBeVisible();
    await page.getByLabel("Numerical offer in INR").fill("4200");
    await page.getByLabel("Buyer message").fill("Can we confirm warranty coverage and ₹4200?");
    await page.getByRole("button", { name: "Submit" }).click();
    await expect(page.getByText(/Round 1 \/ 8/)).toBeVisible({ timeout: 30000 });

    // Verify Buyer view never leaks confidential pricing terms
    const bodyText = await page.locator("body").innerText();
    expect(bodyText.toLowerCase()).not.toContain("min_acceptable_price");
    expect(bodyText.toLowerCase()).not.toContain("cost_basis");
    await expect(page.getByRole("link", { name: "Analytics" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Developer View" })).toHaveCount(0);
    await expect(page.getByText("Developer Trace Inspector")).toHaveCount(0);

    // Knowledge Graph Explorer
    await page.getByRole("link", { name: "Graph", exact: true }).click();
    await expect(page.getByText("Knowledge Graph Explorer")).toBeVisible();

    // Agent Observatory
    await page.getByRole("link", { name: "Observatory", exact: true }).click();
    await expect(page.getByText("Agent Observatory")).toBeVisible();

    // Strategy Lab
    await page.getByRole("link", { name: "Strategy Lab", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Strategy Lab" })).toBeVisible();
    await expect(page.getByText(/Simulated Controlled Benchmark/)).toBeVisible();

    // Analytics
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("link", { name: "Sign in", exact: true }).click();
    await page.getByLabel("Username").fill("test-developer");
    await page.getByLabel("Password").fill(process.env.ARTHA_E2E_PASSWORD!);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByRole("link", { name: "Analytics", exact: true }).click();
    await expect(page.getByText("History & Analytics")).toBeVisible();
    await page.getByRole("link", { name: "Chart", exact: true }).first().click();
    await expect(page.getByText(/Offer Progression/).first()).toBeVisible();
    await page.getByRole("row").filter({hasText: "Debrief"}).first().getByRole("link", {name:"Arena"}).click();
    await expect(page.getByText("Developer Trace Inspector")).toBeVisible();
    await expect(page.getByLabel("Buyer message")).toBeDisabled();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByText("Developer Trace Inspector")).toHaveCount(0);
  });
});
