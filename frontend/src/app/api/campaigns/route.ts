import { createTextProxyResponse, fetchBackend } from "@/server/backend-api";
import { getServerSession } from "@/server/session";

// List and create campaigns (the backend list route sits at /campaigns, which
// the catch-all under [...path] cannot reach without a path segment).
export async function GET() {
  const session = await getServerSession();
  if (!session?.user?.id) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }
  const upstream = await fetchBackend("/campaigns", {
    userId: session.user.id,
    cache: "no-store",
  });
  return createTextProxyResponse(upstream);
}

export async function POST(request: Request) {
  const session = await getServerSession();
  if (!session?.user?.id) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }
  const upstream = await fetchBackend("/campaigns", {
    method: "POST",
    userId: session.user.id,
    headers: { "Content-Type": "application/json" },
    body: await request.text(),
    cache: "no-store",
  });
  return createTextProxyResponse(upstream);
}
