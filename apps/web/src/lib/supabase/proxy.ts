import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { publicEnv } from "@/lib/env";
import { needsMfaStep } from "@/lib/mfa";

/** Refreshes the Supabase session cookie; says whether a user is signed in and whether they still
 *  have to enter their two-factor code. */
export async function refreshSession(request: NextRequest) {
  let response = NextResponse.next({ request });
  const env = publicEnv();
  const supabase = createServerClient(env.NEXT_PUBLIC_SUPABASE_URL, env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (toSet) => {
        for (const { name, value } of toSet) request.cookies.set(name, value);
        response = NextResponse.next({ request });
        for (const { name, value, options } of toSet) response.cookies.set(name, value, options);
      },
    },
  });
  // getUser() validates the token with Supabase Auth (getSession() alone would trust the cookie).
  const { data } = await supabase.auth.getUser();
  const signedIn = data.user !== null;
  return { response, signedIn, needsMfa: signedIn && (await needsMfaStep(supabase)) };
}
