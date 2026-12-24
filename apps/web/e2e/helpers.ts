import { expect, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { freshCode } from "./totp";

/** A fresh synthetic person per test run (example.com is reserved; nothing is ever delivered). */
export function newPerson(label: string) {
  const id = randomBytes(3).toString("hex");
  return { email: `pw-${label}-${id}@example.com`, password: randomBytes(12).toString("base64url") };
}

// Production builds keep the previous page mounted but hidden for fast back-navigation, so after a
// client-side link (e.g. login → register) a hidden form with the same labels can still be in the DOM.
// Always target the visible fields.
export async function register(page: Page, person: { email: string; password: string }) {
  await page.getByLabel("Email").filter({ visible: true }).fill(person.email);
  await page.getByLabel("Password").filter({ visible: true }).fill(person.password);
  await page.getByRole("button", { name: "Create account" }).filter({ visible: true }).click();
}

export async function logIn(page: Page, person: { email: string; password: string }) {
  await page.getByLabel("Email").filter({ visible: true }).fill(person.email);
  await page.getByLabel("Password").filter({ visible: true }).fill(person.password);
  await page.getByRole("button", { name: "Log in" }).filter({ visible: true }).click();
}

export async function logOut(page: Page) {
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

/** Switches on two-factor sign-in from the Security page; returns the authenticator key. */
export async function enableMfa(page: Page): Promise<string> {
  await page.goto("/app/security");
  await expect(page.getByText("Two-factor sign-in is off.")).toBeVisible();
  await page.getByRole("button", { name: "Set up two-factor sign-in" }).click();
  await expect(page.getByRole("img", { name: /QR code/ })).toBeVisible();
  const secret = (await page.getByLabel("Set-up key").textContent())!.trim();
  await page.getByLabel("6-digit code").fill(await freshCode(secret));
  await page.getByRole("button", { name: "Turn on" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Two-factor sign-in is on." })).toBeVisible();
  return secret;
}

/** The web app's public settings (the same values the browser gets). */
export function publicEnv(): Record<string, string> {
  const text = readFileSync(join(__dirname, "..", ".env.local"), "utf-8");
  return Object.fromEntries(
    text
      .split(/\r?\n/)
      .filter((l) => l.includes("=") && !l.startsWith("#"))
      .map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]),
  );
}

function readEnvFile(path: string): Record<string, string> {
  return Object.fromEntries(
    readFileSync(path, "utf-8")
      .split(/\r?\n/)
      .filter((l) => l.includes("=") && !l.startsWith("#"))
      .map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]),
  );
}

/** Gives (or with role=null removes) a C2C staff role through the operator command, the only way
 *  it can be done. Refuses anything but a database on this machine. */
export function setStaffRole(email: string, role: string | null): void {
  const env = readEnvFile(join(__dirname, "..", "..", "..", ".env"));
  const url = env.MIGRATION_DATABASE_URL ?? "";
  if (!/@(127\.0\.0\.1|localhost)(:\d+)?\//.test(url)) throw new Error("staff roles are only set on a local database in tests");
  const args = role
    ? ["run", "python", "-m", "c2c_api.cli", "grant-platform-role", "--email", email, "--role", role]
    : ["run", "python", "-m", "c2c_api.cli", "revoke-platform-role", "--email", email];
  execFileSync("uv", args, {
    cwd: join(__dirname, "..", "..", "api"),
    env: { ...process.env, MIGRATION_DATABASE_URL: url, UV_LINK_MODE: "copy" },
    stdio: "pipe",
  });
}

/** Lists a company as holding made-up data only, so it may add files without a virus scanner.
 *  Refuses anything but a database on this machine. */
export function markMadeUpData(orgId: string): void {
  const env = readEnvFile(join(__dirname, "..", "..", "..", ".env"));
  const url = env.MIGRATION_DATABASE_URL ?? "";
  if (!/@(127\.0\.0\.1|localhost)(:\d+)?\//.test(url)) throw new Error("only a local database is changed in tests");
  const code = [
    "import asyncio, asyncpg, os, sys, uuid",
    "async def go():",
    "    c = await asyncpg.connect(os.environ['DB'])",
    "    await c.execute(\"INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ($1, 'browser test')\", uuid.UUID(sys.argv[1]))",
    "    await c.close()",
    "asyncio.run(go())",
  ].join("\n");
  execFileSync("uv", ["run", "python", "-c", code, orgId], {
    cwd: join(__dirname, "..", "..", "api"),
    env: { ...process.env, DB: url.replace("postgresql+asyncpg:", "postgresql:"), UV_LINK_MODE: "copy" },
    stdio: "pipe",
  });
}
