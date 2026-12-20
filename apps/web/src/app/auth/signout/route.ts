import { createSupabaseServerClient } from "@/lib/supabase/server";

/** Logs out of the app. A plain form posts here (not a server action) so the browser loads a whole new
 *  page: company pages kept or loaded ahead in this tab's memory are gone for the next person. */
export async function POST(request: Request) {
  // Another website must not be able to log someone out. Browsers set this header themselves.
  const from = request.headers.get("sec-fetch-site");
  if (from && from !== "same-origin") return new Response(null, { status: 403 });
  await (await createSupabaseServerClient()).auth.signOut();
  return new Response(null, { status: 303, headers: { Location: "/login" } });
}
