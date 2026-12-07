import { readFile } from "fs/promises";
import path from "path";

export const dynamic = "force-static";

/** Serves the Apple Pay domain association file Apple/Whop expect at this exact path. */
export async function GET() {
  const filePath = path.join(
    process.cwd(),
    "public",
    ".well-known",
    "apple-developer-merchantid-domain-association",
  );
  const body = await readFile(filePath);

  return new Response(body, {
    status: 200,
    headers: {
      "Content-Type": "application/octet-stream",
      "Cache-Control": "public, max-age=0, must-revalidate",
    },
  });
}
