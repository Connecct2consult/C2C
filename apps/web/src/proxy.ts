import { NextResponse, type NextRequest } from "next/server";
import { mfaStepPath } from "@/lib/mfa";
import { isPreviewMode, previewPasswordOk } from "@/lib/preview";
import { isProtectedPath } from "@/lib/routes";
import { refreshSession } from "@/lib/supabase/proxy";

export async function proxy(request: NextRequest) {
  // Shared review preview: the browser asks for the preview password before any page.
  if (!previewPasswordOk(request.headers.get("authorization"))) {
    return new NextResponse("This preview is password protected.", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="Connect2Consult preview", charset="UTF-8"', "Cache-Control": "no-store" },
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
