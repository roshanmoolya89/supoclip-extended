import { getPrismaClient } from "@/server/prisma";
import { getServerSession } from "@/server/session";
import { presetError } from "@/lib/upload-planner";

export async function GET() {
  const id = (await getServerSession())?.user?.id;
  if (!id) return new Response(null, { status: 401 });
  const user = await getPrismaClient().user.findUniqueOrThrow({
    where: { id },
    select: { upload_presets: true },
  });
  return Response.json(user.upload_presets);
}

export async function PUT(request: Request) {
  const id = (await getServerSession())?.user?.id;
  if (!id) return new Response(null, { status: 401 });
  const presets = await request.json().catch(() => null);
  if (
    !Array.isArray(presets) ||
    presets.some(presetError) ||
    new Set(presets.map((p) => p.name.trim().toLowerCase())).size !== presets.length
  )
    return new Response("Invalid or duplicate preset", { status: 422 });
  await getPrismaClient().user.update({
    where: { id },
    data: { upload_presets: presets },
    select: { id: true },
  });
  return new Response(null, { status: 204 });
}
