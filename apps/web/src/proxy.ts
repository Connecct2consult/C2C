import { NextResponse, type NextRequest } from "next/server";
import { mfaStepPath } from "@/lib/mfa";
import { isProtectedPath } from "@/lib/routes";
import { refreshSession } from "@/lib/supabase/proxy";

export async function proxy(request: NextRequest) {
  const { response, signedIn, needsMfa } = await refreshSession(request);
  const { pathname, search } = request.nextUrl;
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
