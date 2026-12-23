import { accessStamp } from "@/lib/request-access";
import { getMe } from "@/lib/session";

const headers = { "Cache-Control": "private, no-store", Vary: "Cookie" };

/** Refresh only the permission stamp. No applicant data, names or organisation IDs leave this route. */
export async function GET(request: Request) {
  const area = new URL(request.url).searchParams.get("area");
  if (area !== "requests" && area !== "reports") return new Response(null, { status: 400, headers });
  try {
    const me = await getMe();
    if (!me) return new Response(null, { status: 401, headers });
    const stamp = accessStamp(me, area);
    return stamp ? Response.json({ stamp }, { headers }) : new Response(null, { status: 403, headers });
  } catch {
    return new Response(null, { status: 503, headers });
  }
}
