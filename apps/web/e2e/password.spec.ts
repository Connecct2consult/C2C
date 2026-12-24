import { expect, test } from "@playwright/test";
import { logIn, logOut, newPerson, publicEnv, register } from "./helpers";

test("change password: current one checked, other sessions signed out, new one works", async ({ page, request }) => {
  const p = newPerson("pw");
  await page.goto("/register");
  await register(page, p);
  await expect(page).toHaveURL(/\/app$/);

  // Another "browser": a second session for the same person, straight from Supabase.
  const env = publicEnv();
  const tokenRes = await request.post(`${env.NEXT_PUBLIC_SUPABASE_URL}/auth/v1/token?grant_type=password`, {
    headers: { apikey: env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY },
    data: { email: p.email, password: p.password },
  });
  expect(tokenRes.ok()).toBeTruthy();
  const other = { Authorization: `Bearer ${(await tokenRes.json()).access_token}` };
  expect((await request.get(`${env.API_BASE_URL}/v1/me`, { headers: other })).status()).toBe(200);

  await page.goto("/app/security");
  const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Change password" }) });
  const newPassword = `${p.password}-new`;

  // A wrong current password is refused.
  await form.getByLabel("Current password").fill("not-my-password");
  await form.getByLabel(/^New password \(/).fill(newPassword);
  await form.getByLabel("New password again").fill(newPassword);
  await form.getByRole("button", { name: "Change password" }).click();
  await expect(form.getByText("That is not your current password")).toBeVisible();

  // The two new ones must match.
  await form.getByLabel("Current password").fill(p.password);
  await form.getByLabel(/^New password \(/).fill(newPassword);
  await form.getByLabel("New password again").fill(`${newPassword}x`);
  await form.getByRole("button", { name: "Change password" }).click();
  await expect(form.getByText("The two new passwords are not the same")).toBeVisible();

  // The real change: this browser stays signed in, the other session is signed out at once.
  await form.getByLabel("Current password").fill(p.password);
  await form.getByLabel(/^New password \(/).fill(newPassword);
  await form.getByLabel("New password again").fill(newPassword);
  await form.getByRole("button", { name: "Change password" }).click();
  await expect(form.getByText(/^Password changed\./)).toBeVisible();
  expect((await request.get(`${env.API_BASE_URL}/v1/me`, { headers: other })).status()).toBe(401);
  await page.goto("/app");
  await expect(page).toHaveURL(/\/app$/);

  // The old password no longer opens the account; the new one does.
  await logOut(page);
  await logIn(page, p);
  // Wait for the refusal: the form clears itself after it, and typing earlier would be wiped.
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
  await logIn(page, { email: p.email, password: newPassword });
  await expect(page).toHaveURL(/\/app$/);
});
