import { expect, test } from "@playwright/test";
import { enableMfa, logIn, logOut, newPerson, publicEnv, register } from "./helpers";
import { freshCode, totp } from "./totp";

test("authenticator code generator matches the RFC 6238 test vector", () => {
  // RFC 6238 appendix B: secret "12345678901234567890" (base32 below), T = 59 s -> 94287082 (8 digits).
  expect(totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59_000)).toBe("287082");
});

test("two-factor sign-in: switch on, required at every login, refused without the code, switch off", async ({
  page,
  request,
}) => {
  // Up to three waits for a new 30-second code: allow more than the default 60 s.
  test.setTimeout(180_000);
  const p = newPerson("mfa");
  await page.goto("/register");
  await register(page, p);
  await expect(page).toHaveURL(/\/app$/);

  const secret = await enableMfa(page);
  await page.reload();
  await expect(page.getByText("Two-factor sign-in is on.")).toBeVisible();
  await logOut(page);

  // The password alone now leads to the code step, and the app stays closed until it is entered.
  await logIn(page, p);
  await expect(page).toHaveURL(/\/login\/mfa\?next=%2Fapp$/);
  await page.goto("/app/security");
  await expect(page).toHaveURL(/\/login\/mfa\?next=%2Fapp%2Fsecurity$/);

  // The API itself refuses a password-only session for this person (not just the web pages).
  const env = publicEnv();
  const tokenRes = await request.post(`${env.NEXT_PUBLIC_SUPABASE_URL}/auth/v1/token?grant_type=password`, {
    headers: { apikey: env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY },
    data: { email: p.email, password: p.password },
  });
  expect(tokenRes.ok()).toBeTruthy();
  const { access_token } = await tokenRes.json();
  const apiRes = await request.get(`${env.API_BASE_URL}/v1/me`, { headers: { Authorization: `Bearer ${access_token}` } });
  expect(apiRes.status()).toBe(403);
  expect((await apiRes.json()).error.code).toBe("mfa_required");

  // A wrong code is refused; the right one opens the page they asked for.
  const right = totp(secret);
  await page.getByLabel("6-digit code").filter({ visible: true }).fill(right === "000000" ? "111111" : "000000");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText(/That code did not work/)).toBeVisible();
  await page.getByLabel("6-digit code").filter({ visible: true }).fill(await freshCode(secret));
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/app\/security$/);

  // Switching it off needs a current code.
  await page.getByLabel("6-digit code").filter({ visible: true }).fill(await freshCode(secret));
  await page.getByRole("button", { name: "Turn off" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Two-factor sign-in is off." })).toBeVisible();
  await logOut(page);
  await logIn(page, p);
  await expect(page).toHaveURL(/\/app$/);
});

test("lost phone: a saved recovery code switches two-factor off once, and only once", async ({ page }) => {
  test.setTimeout(120_000);
  const p = newPerson("recover");
  await page.goto("/register");
  await register(page, p);
  await expect(page).toHaveURL(/\/app$/);
  await enableMfa(page);
  await page.reload();

  // Ten codes, shown once.
  await expect(page.getByText("You have no unused recovery codes.")).toBeVisible();
  await page.getByRole("button", { name: "Create recovery codes" }).click();
  const list = page.getByRole("list", { name: "Your recovery codes" });
  await expect(list.getByRole("listitem")).toHaveCount(10);
  const codes = await list.getByRole("listitem").allTextContents();
  await page.reload();
  await expect(page.getByText("You have 10 unused recovery codes left.")).toBeVisible();
  await expect(page.getByRole("list", { name: "Your recovery codes" })).toHaveCount(0);
  await logOut(page);

  // Phone gone: password, then a recovery code instead of the app's code (typed loosely).
  await logIn(page, p);
  await expect(page).toHaveURL(/\/login\/mfa/);
  await page.getByText("Lost your phone? Use a recovery code").click();
  await page.getByLabel("Recovery code").filter({ visible: true }).fill("AAAA-BBBB-CCCC-DDDD");
  await page.getByRole("button", { name: "Use recovery code" }).click();
  await expect(page.getByText("That recovery code is not valid or was already used.")).toBeVisible();
  await page.getByLabel("Recovery code").filter({ visible: true }).fill(codes[2].toLowerCase());
  await page.getByRole("button", { name: "Use recovery code" }).click();
  await expect(page).toHaveURL(/\/app\/security\?recovered=1$/);
  await expect(page.getByText(/You used a recovery code/)).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "Two-factor sign-in is off." })).toBeVisible();

  // Back in with the password alone.
  await logOut(page);
  await logIn(page, p);
  await expect(page).toHaveURL(/\/app$/);
});

test("organisation owners are reminded to switch on two-factor sign-in", async ({ page }) => {
  const p = newPerson("remind");
  await page.goto("/register");
  await register(page, p);
  await expect(page.getByText(/Protect your account with two-factor sign-in/)).toHaveCount(0); // not an owner yet
  await page.getByLabel("Organization name").filter({ visible: true }).fill("Reminder Co");
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Reminder Co" })).toBeVisible(); // lands on the company overview
  await page.goto("/app");
  await expect(page.getByText(/Protect your account with two-factor sign-in/)).toBeVisible();
  await enableMfa(page);
  await page.goto("/app");
  await expect(page.getByText(/Protect your account with two-factor sign-in/)).toHaveCount(0);
});
