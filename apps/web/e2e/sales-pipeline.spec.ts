import { expect, test } from "@playwright/test";
import { enableMfa, newPerson, register, setStaffRole } from "./helpers";

const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";
const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("staff turn a website request into a lead, work it through the pipeline and see it on the overview", async ({
  page,
  request,
}) => {
  const tag = Date.now().toString(36);
  const visitor = `Pipeline Visitor ${tag}`;
  // A visitor sends a consultation request through the public website endpoint (synthetic data).
  const sent = await request.post(`${API}/v1/public/enquiries`, {
    data: {
      kind: "consultation",
      name: visitor,
      email: `visitor-${tag}@example.com`,
      company: `Visitor Co ${tag}`,
      topic: "advisory",
      message: "We would like help with our month-end close.",
      preferred_times: "Weekday mornings",
      consent: true,
    },
  });
  expect(sent.status()).toBe(201);

  const staff = newPerson("sales");
  await page.goto("/register");
  await register(page, staff);
  await expect(page).toHaveURL(/\/app$/);
  setStaffRole(staff.email, "internal_employee");
  try {
    await enableMfa(page);

    // Overview: real counts with how each one is calculated.
    await page.goto("/app/platform");
    await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Sales pipeline" })).toBeVisible();
    await expect(page.getByText(/Won ÷ \(won \+ lost\)/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Coming in later phases" })).toBeVisible();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/founder-overview-empty.png`, fullPage: true });

    // Website request -> lead.
    const nav = page.getByRole("navigation", { name: "C2C staff" });
    await nav.getByRole("link", { name: "Website enquiries" }).click();
    const row = page.getByRole("row").filter({ hasText: visitor });
    await row.getByRole("button", { name: /Create lead/ }).click();
    await expect(page.getByRole("heading", { level: 1, name: visitor })).toBeVisible();
    await expect(page.getByText("Created from a website request")).toBeVisible();
    const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Save changes" }) });
    await expect(form.getByLabel("Source")).toHaveValue("website_consultation");
    await expect(form.getByLabel("Notes")).toHaveValue(/month-end close/);

    // Value without a currency is refused; with one it saves.
    await form.getByLabel("Stage").selectOption("proposal");
    await form.getByLabel("Estimated value").fill("12500");
    await form.getByRole("button", { name: "Save changes" }).click();
    await expect(form.getByText("Choose the currency of the estimated value.")).toBeVisible();
    await expect(form.getByLabel("Stage")).toHaveValue("proposal"); // what was typed is kept
    await expect(form.getByLabel("Estimated value")).toHaveValue("12500");
    await form.getByLabel("Currency").fill("usd");
    await form.getByRole("button", { name: "Save changes" }).click();
    await expect(form.getByText("Saved.")).toBeVisible();

    // Log a call.
    const log = page.locator("form").filter({ has: page.getByRole("button", { name: "Log it" }) });
    await log.getByLabel("Type").selectOption("call");
    await log.getByLabel("What happened").fill(`Discovery call ${tag}`);
    await log.getByRole("button", { name: "Log it" }).click();
    await expect(page.getByRole("listitem").filter({ hasText: `Discovery call ${tag}` })).toContainText("Call");
    await expect(log.getByLabel("What happened")).toHaveValue("");

    // The request now links to the lead instead of offering a second one.
    await page.goto("/app/platform/enquiries");
    await expect(page.getByRole("row").filter({ hasText: visitor }).getByRole("link", { name: /Open lead/ })).toBeVisible();

    // Pipeline list: filter by stage and search.
    await nav.getByRole("link", { name: "Sales pipeline" }).click();
    await page.getByRole("searchbox", { name: "Search", exact: true }).fill(visitor);
    await page.getByLabel("Stage", { exact: true }).selectOption("proposal");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByRole("status")).toHaveText("1 lead");
    const leadRow = page.getByRole("row").filter({ hasText: visitor });
    await expect(leadRow).toContainText("Proposal");
    await expect(leadRow).toContainText("$12,500.00");

    if (SHOTS) await page.screenshot({ path: `${SHOTS}/sales-list.png`, fullPage: true });
    // Phone: the pipeline, the website requests and the overview fit the screen (wide tables
    // scroll inside their own box).
    await page.setViewportSize({ width: 375, height: 812 });
    for (const url of ["/app/platform/sales", "/app/platform/enquiries", "/app/platform"]) {
      await page.goto(url);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/phone-${url.split("/").pop()}.png`, fullPage: true });
    }
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(`/app/platform/sales?q=${encodeURIComponent(visitor)}`);

    // Employees can't delete leads.
    await page.getByRole("row").filter({ hasText: visitor }).getByRole("link", { name: visitor }).click();
    await expect(page.getByRole("heading", { level: 1, name: visitor })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Delete lead" })).toHaveCount(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/sales-lead.png`, fullPage: true });

    // An administrator can, after confirming.
    setStaffRole(staff.email, "platform_admin");
    await page.reload();
    await expect(page.getByRole("button", { name: "Delete lead" })).toBeDisabled(); // until confirmed
    await page.getByLabel("Yes, delete this lead and its activity.").check();
    await page.getByRole("button", { name: "Delete lead" }).click();
    await expect(page).toHaveURL(/\/app\/platform\/sales$/);
    await page.getByRole("searchbox", { name: "Search", exact: true }).fill(visitor);
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText("No leads match these filters.")).toBeVisible();

    // The staff activity log has a plain label for every sales event, and no lead names.
    await page.goto("/app/platform/audit");
    await expect(page.getByRole("row").filter({ hasText: "Turned a website request into a lead" }).first()).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: "Deleted a lead" }).first()).toBeVisible();
    await expect(page.getByText("platform.", { exact: false }).filter({ visible: true })).toHaveCount(0);
    await expect(page.getByText(visitor).filter({ visible: true })).toHaveCount(0);
  } finally {
    setStaffRole(staff.email, null);
  }
});
