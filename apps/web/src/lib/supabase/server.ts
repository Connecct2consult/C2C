import "server-only";
import { createServerClient } from "@supabase/ssr";
import { io } from "next/cache";
import { cookies } from "next/headers";
import { publicEnv } from "@/lib/env";

/** Supabase client for Server Components / Server Functions. Used for AUTH ONLY (DECISION_LOG D-06):
 *  application data is always read through the FastAPI backend. */
export async function createSupabaseServerClient() {
  // Read cookies first: it marks this as request-time work, so nothing below runs at build time.
  const cookieStore = await cookies();
  // The Supabase client reads the clock (token expiry); tell Next.js this is request-time I/O.
  await io();
  const env = publicEnv();
  return createServerClient(env.NEXT_PUBLIC_SUPABASE_URL, env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, {
    cookies: {
      getAll: () => cookieStore.getAll(),
      setAll: (toSet) => {
        try {
          for (const { name, value, options } of toSet) cookieStore.set(name, value, options);
        } catch {
          // Called from a Server Component, where cookies are read-only. proxy.ts refreshes sessions.
        }
      },
    },
  });
}
