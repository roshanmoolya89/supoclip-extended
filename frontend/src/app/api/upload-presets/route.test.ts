import { GET, PUT } from "./route";
import { getPrismaClient } from "@/server/prisma";
import { getServerSession } from "@/server/session";

vi.mock("@/server/session", () => ({ getServerSession: vi.fn() }));
vi.mock("@/server/prisma", () => ({ getPrismaClient: vi.fn() }));

const preset = {
  name: "Example",
  zone: "UTC",
  limit: null,
  intervals: [{ name: "Night", start: "00:00", gap: 15 }],
};
const save = (body: unknown) =>
  PUT(
    new Request("https://example.com/api/upload-presets", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  );

it("requires authentication for reading and saving", async () => {
  vi.mocked(getServerSession).mockResolvedValue(null);
  expect((await GET()).status).toBe(401);
  expect((await save([])).status).toBe(401);
});

it("validates presets and scopes reads and writes to the signed-in user", async () => {
  vi.mocked(getServerSession).mockResolvedValue({ user: { id: "demo" } } as never);
  const update = vi.fn();
  const findUniqueOrThrow = vi.fn().mockResolvedValue({ upload_presets: [preset] });
  vi.mocked(getPrismaClient).mockReturnValue({ user: { update, findUniqueOrThrow } } as never);
  for (const invalid of [
    [preset, preset],
    [{ ...preset, zone: "invalid" }],
    [null],
    [{ ...preset, intervals: [] }],
  ]) {
    expect((await save(invalid)).status).toBe(422);
  }
  expect(update).not.toHaveBeenCalled();
  expect((await save([preset])).status).toBe(204);
  expect(update).toHaveBeenCalledWith(
    expect.objectContaining({ where: { id: "demo" }, data: { upload_presets: [preset] } }),
  );
  expect(await (await GET()).json()).toEqual([preset]);
  expect(findUniqueOrThrow).toHaveBeenCalledWith(
    expect.objectContaining({ where: { id: "demo" } }),
  );
});
