// Downloads:  GET|HEAD /docker/registry/v2/blobs/sha256/xx/<digest>/data   a layer, addressed by its digest
//             GET|HEAD /<READ_KEY>/<object key>                            anything else
//             streamed from R2, Range supported
// Uploads (header x-upload-key: <UPLOAD_KEY>), used by nd/tools/r2-images/sync.py:
//   GET  /_up/head?key=K                                  {size} or 404
//   PUT  /_up/put?key=K                                   small object in one request
//   POST /_up/create?key=K                                {uploadId}
//   PUT  /_up/part?key=K&uploadId=U&n=N                   one part (under 100 MB) -> {n, etag}
//   POST /_up/complete?key=K&uploadId=U                   body: [{n, etag}, ...]
interface Env { BUCKET: R2Bucket; READ_KEY: string; UPLOAD_KEY: string }

async function same(a: string, b: string): Promise<boolean> {
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([crypto.subtle.digest("SHA-256", enc.encode(a)), crypto.subtle.digest("SHA-256", enc.encode(b))]);
  return crypto.subtle.timingSafeEqual(x, y);
}
const LAYER = /^\/docker\/registry\/v2\/blobs\/sha256\/[0-9a-f]{2}\/[0-9a-f]{64}\/data$/;
const json = (v: unknown, status = 200) => Response.json(v, { status });

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const url = new URL(req.url);
    if (url.pathname.startsWith("/_up/")) {
      if (!(await same(req.headers.get("x-upload-key") ?? "", env.UPLOAD_KEY))) return new Response("not found", { status: 404 });
      const key = url.searchParams.get("key") ?? "", op = url.pathname.slice(5);
      if (!key || key.includes("..")) return json({ error: "bad key" }, 400);
      if (op === "head" && req.method === "GET") {
        const o = await env.BUCKET.head(key);
        return o ? json({ size: o.size }) : json({ error: "missing" }, 404);
      }
      if (op === "put" && req.method === "PUT") { await env.BUCKET.put(key, req.body); return json({ ok: true }); }
      if (op === "create" && req.method === "POST") return json({ uploadId: (await env.BUCKET.createMultipartUpload(key)).uploadId });
      const up = env.BUCKET.resumeMultipartUpload(key, url.searchParams.get("uploadId") ?? "");
      if (op === "part" && req.method === "PUT" && req.body) {
        const n = Number(url.searchParams.get("n"));
        const part = await up.uploadPart(n, req.body);
        return json({ n: part.partNumber, etag: part.etag });
      }
      if (op === "complete" && req.method === "POST") {
        const parts = (await req.json()) as { n: number; etag: string }[];
        const o = await up.complete(parts.map((p) => ({ partNumber: p.n, etag: p.etag })));
        return json({ ok: true, size: o.size });
      }
      return json({ error: "unknown upload call" }, 400);
    }
    if (req.method !== "GET" && req.method !== "HEAD") return new Response("not found", { status: 404 });
    // The registry's redirect keeps only the host of its base address, so a layer arrives as its plain storage path.
    // That path holds the layer's SHA-256, which only someone logged in to the registry can learn from the manifest:
    // the digest is the key. Anything else needs READ_KEY as the first path segment.
    let key: string;
    if (LAYER.test(url.pathname)) key = url.pathname.slice(1);
    else {
      const cut = url.pathname.indexOf("/", 1);
      if (cut < 0 || !(await same(url.pathname.slice(1, cut), env.READ_KEY))) return new Response("not found", { status: 404 });
      key = decodeURIComponent(url.pathname.slice(cut + 1));
    }
    const headers = new Headers({ "Accept-Ranges": "bytes", "Cache-Control": "private, no-store", "Content-Type": "application/octet-stream" });
    if (req.method === "HEAD") {
      const o = await env.BUCKET.head(key);
      if (!o) return new Response("not found", { status: 404 });
      headers.set("Content-Length", String(o.size)); headers.set("ETag", o.httpEtag);
      return new Response(null, { headers });
    }
    const o = await env.BUCKET.get(key, { range: req.headers });
    if (!o) return new Response("not found", { status: 404 });
    headers.set("ETag", o.httpEtag);
    const r = o.range as { offset?: number; length?: number } | undefined;
    if (req.headers.has("range") && r && r.offset !== undefined) {
      const len = r.length ?? o.size - r.offset;
      headers.set("Content-Range", `bytes ${r.offset}-${r.offset + len - 1}/${o.size}`); headers.set("Content-Length", String(len));
      return new Response(o.body, { status: 206, headers });
    }
    headers.set("Content-Length", String(o.size));
    return new Response(o.body, { headers });
  },
} satisfies ExportedHandler<Env>;
