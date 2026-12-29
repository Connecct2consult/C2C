import { expect, test, type Page } from "@playwright/test";
import { newPerson, register } from "./helpers";

/** The live office on the dashboard with real requests (the local API's simulated AI is enough), and
 *  the made-up example on the public website. */

// Drawing the 3D office is slow work for a browser without a screen.
test.describe.configure({ timeout: 120_000 });

const person = (page: Page, name: string) => page.getByRole("button", { name: new RegExp(`^${name}, `) });
const panel = (page: Page) => page.getByRole("complementary", { name: "Live work" });
const askBox = (page: Page) => page.getByRole("combobox", { name: /Tell Adam what you need/ });
const drawn = (page: Page) => expect(page.locator("[data-drawing=on], [data-drawing=list]")).toBeVisible();

async function newCompany(page: Page, label: string) {
  const name = `Office Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, newPerson(label));
  await page.getByLabel("Organization name").filter({ visible: true }).fill(name);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await drawn(page);
}

test("a request to one employee: real steps, the answer, a follow-up and Adam's plan", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await newCompany(page, "office");

  // Nobody is working: the team rests, and three things to start fill the message box.
  await expect(person(page, "Sarah")).toHaveAccessibleName(/Resting/);
  await expect(person(page, "Emma")).toHaveAccessibleName(/Coming soon/);
  await page.getByRole("button", { name: "Plan a budget for next quarter" }).click();
  await expect(askBox(page)).toHaveValue("Plan a budget for next quarter");
  await expect(askBox(page)).toBeFocused();

  // Too short: refused, and the words stay.
  await askBox(page).fill("hi");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert").filter({ hasText: "Write at least 5 characters." })).toBeVisible();
  await expect(askBox(page)).toHaveValue("hi");

  // @ chooses someone; Emma, who is not ready, is not offered.
  await askBox(page).fill("@e");
  await expect(page.getByRole("option")).toHaveCount(0);
  await askBox(page).fill("@sa");
  await expect(page.getByRole("option", { name: /Sarah/ })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(askBox(page)).toHaveValue("@Sarah ");
  await askBox(page).fill("@Sarah write about our sourdough");
  await page.keyboard.press("Enter");

  // Her panel opens and the steps arrive by themselves.
  await expect(panel(page).getByRole("heading", { name: "Sarah AI" })).toBeVisible();
  const log = panel(page).getByRole("log");
  await expect(log).toContainText("Adam gave me this task");
  await expect(log).toContainText("Reading the request");
  await expect(log).toContainText("Sent to Adam for checking");
  await expect(panel(page).getByRole("link", { name: "Open" })).toBeVisible();
  await expect(panel(page)).toContainText("Practice answer: no AI was used");

  // A message about finished work is a follow-up; it can be made a new task.
  await expect(panel(page)).toContainText("About “write about our sourdough”");
  await panel(page).getByLabel("Message Sarah").fill("Make it a little shorter");
  await page.keyboard.press("Enter");
  await expect(panel(page).getByRole("heading", { name: "Make it a little shorter" })).toBeVisible();
  await expect(panel(page).getByRole("link", { name: "Open" })).toBeVisible();

  // Escape closes it and gives the keyboard back; Adam shows the whole plan.
  await page.keyboard.press("Escape");
  await expect(panel(page)).toBeHidden();
  await expect(person(page, "Sarah")).toBeFocused();
  await person(page, "Adam").click();
  await expect(panel(page)).toContainText("Sarah: Make it a little shorter");
  await expect(panel(page).getByRole("log")).toContainText("Your answer is ready: Make it a little shorter");
  await page.keyboard.press("Escape");

  const done = page.getByRole("region", { name: "Done today" });
  await expect(done.getByRole("link", { name: "Open" })).toHaveCount(2);
  await done.getByRole("link", { name: "Open" }).first().click();
  await expect(page).toHaveURL(/\/command\/[\w-]+$/);
  expect(errors).toEqual([]);
});

test("questions, approvals, waiting work and a colleague's request", async ({ page }) => {
  const now = new Date().toISOString();
  const event = (id: number, type: string, more = {}) => ({ id, at: now, type, agent: null, position: null, tool: null, files: [], count: null, agents: [], waits: [], ...more });
  await page.route(/\/app\/orgs\/[\w-]+\/office$/, async (route) => {
    const real = await (await route.fetch()).json();
    const task = { simulated: false, created_at: now, started_at: now, finished_at: null, agent: null, waits_for: null, question: null, error: null };
    const snap = {
      ...real,
      team: real.team.map((m: { key: string }) => (m.key === "business_analyst" ? { ...m, colleague: { state: "working", asked_at: now } } : m)),
      tasks: [
        { ...task, id: "00000000-0000-4000-8000-000000000001", title: "Bakery prices", status: "needs_input", question: "Which bakery do you mean?", finished_at: now, events: [event(1, "task.started"), event(2, "task.needs_input")] },
        { ...task, id: "00000000-0000-4000-8000-000000000002", title: "Next year", status: "running", events: [
          event(3, "task.started"), event(4, "plan.shared", { agents: ["finance", "fpa"], waits: [[2, 1]] }), event(5, "step.started", { agent: "finance", position: 1 }),
          event(6, "tool.started", { agent: "finance", position: 1, tool: "knowledge.search" }), event(7, "knowledge.found", { agent: "finance", files: ["Price list", "Costs 2026"] }),
        ] },
      ],
      approvals: [{ id: "00000000-0000-4000-8000-000000000003", agent_key: "marketing", summary: "Mark the blog as done", action_label: "Change a status" }],
    };
    await route.fulfill({ json: snap });
  });
  await newCompany(page, "office-asks");

  const needs = page.getByRole("region", { name: "Needs you" });
  await expect(needs).toContainText("Which bakery do you mean?");
  await expect(needs).toContainText("Mark the blog as done");
  await expect(person(page, "Omar")).toHaveAccessibleName(/Waiting for David/);
  await expect(person(page, "Maya")).toHaveAccessibleName(/Maya is working on a request for a colleague/);

  await person(page, "David").focus();
  await expect(page.getByText("David is working on “Next year”").first()).toHaveCSS("opacity", "1");
  await page.keyboard.press("Enter");
  await expect(panel(page).getByRole("log")).toContainText("Searching your company files");
  await expect(panel(page).getByRole("log")).toContainText("Found 2 files: Price list, Costs 2026");
  await page.keyboard.press("Escape");

  await needs.getByRole("button", { name: "Answer" }).click();
  await expect(panel(page).getByRole("heading", { name: "Adam AI" })).toBeVisible();
  await expect(panel(page).getByLabel("Your answer")).toBeVisible();
  await expect(panel(page)).toContainText("Omar: waiting for David");
  await page.keyboard.press("Escape");
  await needs.getByRole("button", { name: "Decide" }).click();
  await panel(page).getByRole("button", { name: "Approve" }).click(); // it does not exist: the problem shows here
  await expect(panel(page).getByRole("alert")).toBeVisible();
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("the last state stays, and says so, when updates stop", async ({ page }) => {
  await page.route(/\/app\/orgs\/[\w-]+\/office$/, (route) => route.abort());
  await newCompany(page, "office-offline");
  await expect(page.getByText("Live updates stopped for a moment. Trying again.")).toBeVisible();
  await expect(person(page, "Sarah")).toHaveAccessibleName(/Resting/);
});

test("a simple list where 3D cannot open, and on very small screens", async ({ page }) => {
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });
  await newCompany(page, "office-list");
  await expect(page.getByText("The 3D office cannot open on this device")).toBeVisible();
  await person(page, "Sarah").click();
  await expect(panel(page).getByRole("heading", { name: "Sarah AI" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 320, height: 640 });
  await expect(page.locator("canvas")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});

test("the website shows the office as an example, without a server", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  const calls: string[] = [];
  page.on("request", (r) => !/\/_next\/static\//.test(r.url()) && calls.push(`${r.method()} ${r.url()}`));
  await page.getByRole("heading", { name: "Watch your AI team work" }).scrollIntoViewIfNeeded();
  await expect(page.getByText("Example with made-up work")).toBeVisible();
  await drawn(page);
  await expect(person(page, "Emma")).toHaveAccessibleName(/Coming soon/);
  await person(page, "Sarah").focus();
  await page.keyboard.press("Enter");
  await expect(panel(page).getByRole("log")).toContainText("Found 2 files: Price list, Brand guide");
  await expect(panel(page)).toContainText("This is an example");
  await expect(panel(page).getByRole("textbox")).toHaveCount(0);
  // Links that scroll into view are loaded ahead by the site itself; nothing else is asked for.
  expect(calls.filter((c) => !c.includes("_rsc=") && !c.startsWith("GET blob:"))).toEqual([]);
});
