import { expect, test } from "@playwright/test";
import { markMadeUpData, newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

/** Files attached to a request (E6-2): chosen with mouse and keyboard, kept when sending is refused,
 *  shown on the request, and cleared on the next form. */
test("an owner attaches files to a request and to a follow-up", async ({ page }) => {
  test.setTimeout(240_000);
  const orgName = `Attach Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, newPerson("attach-owner"));
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const orgId = page.url().match(/orgs\/([0-9a-f-]{36})/)![1];
  const commandUrl = `/app/orgs/${orgId}/command`;

  // Without files there is nothing to choose from.
  await page.goto(commandUrl);
  await expect(page.getByLabel("What do you need?")).toBeVisible();
  await expect(page.getByText("Attach files")).toHaveCount(0);

  markMadeUpData(orgId);
  await page.goto(`/app/orgs/${orgId}/files`);
  const names = ["Parking rules.txt", "Costs.csv", "Third.txt", "Fourth.txt", "Fifth.txt", "Sixth.txt"];
  await page.getByLabel("Choose files").setInputFiles(
    names.map((name) => ({ name, mimeType: "text/plain", buffer: Buffer.from(`Made up, for ${name}: bay 14 is for visitors.`) })),
  );
  await page.getByRole("button", { name: "Add files now" }).click();
  const results = page.getByRole("list", { name: "Result for each file" });
  await expect(results.getByText("Sixth.txt: added")).toBeVisible({ timeout: 90_000 });

  await page.goto(commandUrl);
  await page.getByText("Attach files").click();
  const chips = page.getByRole("list", { name: "Attached files" });

  // Enter while looking for a file must not send the request.
  await page.getByLabel("What do you need?").fill("Which bay is for visitors?");
  const find = page.getByLabel("Find a file by name");
  await find.fill("PARKING");
  await expect(page.getByRole("checkbox")).toHaveCount(1);
  await find.press("Enter");
  await expect(page).toHaveURL(new RegExp(`${commandUrl}$`));
  await page.getByLabel("Parking rules.txt").focus();
  await page.keyboard.press("Space");
  await expect(chips.getByText("Parking rules.txt")).toBeVisible();

  // At most five: the sixth cannot be ticked.
  await find.fill("");
  for (const name of names.slice(1, 5)) await page.getByRole("checkbox", { name }).check();
  await expect(page.getByText("5 of 5 attached")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "Sixth.txt" })).toBeDisabled();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/attach-picker.png`, fullPage: true });
  for (const name of names.slice(2, 5)) await page.getByRole("button", { name: `Remove ${name}` }).click();
  await expect(page.getByText("2 of 5 attached")).toBeVisible();

  // A refused send keeps both the text and the files.
  const box = page.getByLabel("What do you need?");
  await box.fill("hi");
  await box.evaluate((el: HTMLTextAreaElement) => el.removeAttribute("minlength"));
  await page.getByRole("button", { name: "Send to the AI team" }).click();
  await expect(page.getByText("Write at least 5 characters.")).toBeVisible();
  await expect(chips.getByRole("listitem")).toHaveCount(2);

  // On a phone the open list never makes the page scroll sideways.
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await page.setViewportSize({ width: 1280, height: 800 });

  await page.getByLabel("What do you need?").fill("Which bay is for visitors?");
  await page.getByRole("button", { name: "Send to the AI team" }).click();
  await expect(page).toHaveURL(/\/command\/[\w-]+$/);
  await expect(page.getByRole("heading", { name: "Attached files" })).toBeVisible();
  const request = page.getByRole("region", { name: "Your request" });
  await expect(request.getByRole("link", { name: "Parking rules.txt" })).toBeVisible();
  await expect(request.getByRole("link", { name: "Costs.csv" })).toBeVisible();
  const timeline = page.getByRole("region", { name: "Progress" });
  await expect(timeline.getByText("Your answer is ready.")).toBeVisible({ timeout: 180_000 });
  await expect(timeline.getByText("The AI team read 2 attached files.")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/attach-request.png`, fullPage: true });

  // A follow-up starts with no files, and has its own.
  await expect(page.getByText("0 of 5 attached").filter({ visible: true })).toBeVisible();
  await page.getByText("Attach files").filter({ visible: true }).click();
  await page.getByRole("checkbox", { name: "Third.txt" }).check();
  const first = page.url();
  await page.getByLabel("Your follow-up").fill("And what does the third file say?");
  await page.getByRole("button", { name: "Send to the AI team" }).filter({ visible: true }).click();
  await expect(page).not.toHaveURL(first);
  await expect(page.getByRole("region", { name: "Your request" }).getByRole("link", { name: "Third.txt" }).filter({ visible: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Your request" }).getByRole("link", { name: "Costs.csv" }).filter({ visible: true })).toHaveCount(0);

  // The new-request form is empty again.
  await page.goto(commandUrl);
  await expect(page.getByText("0 of 5 attached").filter({ visible: true })).toBeVisible();
});
