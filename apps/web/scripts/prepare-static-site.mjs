// Prepares a THROWAWAY checkout for the GitHub Pages build (.github/workflows/pages.yml).
// GitHub Pages serves fixed files only, so this:
//   1. removes the signed-in app, sign-in pages and the request proxy (they need a server);
//   2. swaps the enquiry server action for a stub (the form posts to Web3Forms there instead:
//      src/lib/site/enquiry-static.ts), because a static export cannot contain server actions;
//   3. marks robots.txt, the sitemap and the share image as fixed files (an export requires it,
//      and Cache Components, on in every other build, forbids that marking in the source).
// It deletes files, so it refuses to run outside GitHub Actions unless given --throwaway-copy.

import { appendFileSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

if (process.env.GITHUB_ACTIONS !== "true" && !process.argv.includes("--throwaway-copy")) {
  console.error("prepare-static-site: this deletes the app routes. Run it only in a throwaway copy (--throwaway-copy).");
  process.exit(1);
}

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const at = (p) => join(web, p);

for (const p of ["src/app/(app)", "src/app/(auth)", "src/app/auth", "src/app/invite", "src/proxy.ts", "src/lib/__tests__"]) {
  rmSync(at(p), { recursive: true, force: true });
}

writeFileSync(
  at("src/app/(public)/enquiry-actions.ts"),
  `// GitHub Pages build (scripts/prepare-static-site.mjs): no server, so the form uses
// src/lib/site/enquiry-static.ts and this is never called.
import type { EnquiryState } from "@/lib/site/enquiry";

export type { EnquiryState };

export async function submitEnquiry(_prev: EnquiryState, _formData: FormData): Promise<EnquiryState> {
  throw new Error("There is no server on the GitHub Pages build.");
}
`,
);

for (const p of ["src/app/robots.ts", "src/app/sitemap.ts", "src/app/opengraph-image.tsx"]) {
  if (!readFileSync(at(p), "utf8").includes("export const dynamic")) {
    appendFileSync(at(p), '\nexport const dynamic = "force-static";\n');
  }
}

console.log("prepare-static-site: public website only, ready for a static export.");
