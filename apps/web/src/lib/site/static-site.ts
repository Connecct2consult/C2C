/** GitHub Pages build of the public website (founder's decision, 2026-12-17).
 *
 *  GitHub Pages hosts fixed files only: no server code runs there. The workflow
 *  .github/workflows/pages.yml removes the signed-in app routes and builds with
 *  NEXT_PUBLIC_STATIC_SITE=true, which:
 *   - exports every public page as plain HTML (next.config.ts: output "export");
 *   - sends the enquiry form from the browser to Web3Forms (NEXT_PUBLIC_WEB3FORMS_KEY),
 *     which emails it to the founder, instead of to the C2C API;
 *   - hides the "Log in" links, because the app is not on GitHub Pages.
 *  Unset everywhere else (laptop, Netlify preview, CI), so nothing changes there. */

export function isStaticSite(): boolean {
  return process.env.NEXT_PUBLIC_STATIC_SITE === "true";
}

/** Search engines may list the site only once the founder says so (NEXT_PUBLIC_SITE_INDEXABLE). */
export function isIndexable(): boolean {
  return process.env.NEXT_PUBLIC_SITE_INDEXABLE === "true";
}

/** Web3Forms public access key. It is designed to sit in web pages: it only lets people send
 *  messages to the founder's inbox. Comes from the GitHub repository variable WEB3FORMS_KEY. */
export function web3formsKey(): string | undefined {
  const key = process.env.NEXT_PUBLIC_WEB3FORMS_KEY?.trim();
  return key ? key : undefined;
}

export const WEB3FORMS_ENDPOINT = "https://api.web3forms.com/submit";
