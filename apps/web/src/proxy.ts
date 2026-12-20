import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";
import { mfaStepPath } from "@/lib/mfa";
import { isPreviewMode, previewPasswordOk } from "@/lib/preview";
import { isProtectedPath } from "@/lib/routes";
import { refreshSession } from "@/lib/supabase/proxy";
import { wakeApi } from "@/lib/wake-api";

/** Shown when the password box was cancelled, or can't appear (inside a frame or a dashboard preview). */
const PREVIEW_LOCKED_PAGE = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Connect2Consult preview</title></head>
<body style="margin:0;min-height:100vh;display:grid;place-items:center;font-family:system-ui,sans-serif;background:#f6f7f9;color:#0f1b2d">
<main style="max-width:28rem;padding:2rem;text-align:center">
<h1 style="font-size:1.4rem;margin:0 0 .75rem">This preview is password protected</h1>
<p style="line-height:1.6;margin:0 0 1rem">Open this link in its own browser tab. Your browser will ask for a user name and a password:
type any name, and the password you were given.</p>
<p style="line-height:1.6;margin:0;color:#4a5568">If no box appears, reload the page.</p>
</main></body></html>`;

export async function proxy(request: NextRequest, event: NextFetchEvent) {
  // In the background: no page waits for this.
  const waking = isPreviewMode() ? null : wakeApi();
  if (waking) event.waitUntil(waking);
  // Shared review preview: the browser asks for the preview password before any page.
  if (!previewPasswordOk(request.headers.get("authorization"))) {
    return new NextResponse(PREVIEW_LOCKED_PAGE, {
      status: 401,
      headers: {
        "WWW-Authenticate": 'Basic realm="Connect2Consult preview", charset="UTF-8"',
        "Cache-Control": "no-store",
        "Content-Type": "text/html; charset=utf-8",
      },
    });
  }
  const { pathname, search } = request.nextUrl;
  // The preview has no sign-in service: nobody is signed in, and no session call is made.
  if (isPreviewMode()) {
    if (isProtectedPath(pathname)) return NextResponse.redirect(new URL("/login", request.url));
    return NextResponse.next();
  }
  const { response, signedIn, needsMfa } = await refreshSession(request);
  if (isProtectedPath(pathname)) {
    if (!signedIn) {
      const login = new URL("/login", request.url);
      login.searchParams.set("next", `${pathname}${search}`);
      return NextResponse.redirect(login);
    }
    // Password done but two-factor code not yet: the API would refuse anyway (403 mfa_required).
    if (needsMfa) return NextResponse.redirect(new URL(mfaStepPath(`${pathname}${search}`), request.url));
  }
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
