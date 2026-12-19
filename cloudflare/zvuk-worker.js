// Prestonica: "Slušaj tekst" (Cloudflare Worker + R2).  Ruta: prestonica.rs/api/zvuk*
//
// GET /api/zvuk?u=vesti/<slug>.html  ->  audio/mpeg u glasu Prestonice (ElevenLabs).
// Prvi klik na članak pravi snimak i čuva ga u R2 (ZVUK); svaki sledeći ide odmah iz R2, sa premotavanjem (Range).
// Trošak samo za ono što se stvarno sluša; dnevni limit znakova, posle limita 429 pa plejer prelazi na glas pregledača.
//
// Veze (Settings > Bindings):  R2 bucket "prestonica-zvuk" kao ZVUK
// Tajna (Settings > Variables, tip Secret):  ELEVENLABS_KEY
// Glas: "Prestonica anker B" (ElevenLabs SNefkZFJLHW1rJcS3FU1), jedini glas Prestonice od 20.12.2026 (Daniel: TV glas svuda).
// Stari glas za Instagram (tHu19AquETbqcD1EtlLX) se više ne koristi; njegovi snimci ostaju u R2 pod v4/ kao arhiva.
// Obične promenljive (nije obavezno):  glas zaključan na eleven_v4 kao u rilsovima (8.12.2026), DNEVNI_LIMIT (podrazumevano 10000 znakova, oko 6 tekstova)

const SAJT = "https://prestonica.rs";
const MAX_ZNAKOVA = 4500;   // najviše po tekstu
const TZ = "Europe/Belgrade";
const GLAS = "SNefkZFJLHW1rJcS3FU1";

function odg(body, status, extra) {
  return new Response(body, { status, headers: Object.assign({ "Access-Control-Allow-Origin": SAJT, "Cache-Control": "no-store" }, extra || {}) });
}

async function tekst(put) {
  const r = await fetch(`${SAJT}/${put}`, { cf: { cacheTtl: 300 } });
  if (!r.ok) return "";
  const delovi = [];
  let cur = null;
  const uzmi = (sel) => ({
    element(el) { cur = { t: "" }; delovi.push(cur); el.onEndTag(() => { cur = null; }); },
    text(t) { if (cur) cur.t += t.text; },
  });
  await new HTMLRewriter()
    .on(".art-head h1", uzmi())
    .on(".art-head .art-lead", uzmi())
    .on(".art-body > p", uzmi())
    .on(".art-body > h2.art-h", uzmi())
    .transform(r).arrayBuffer();
  let s = delovi.map((d) => d.t.replace(/\s+/g, " ").trim()).filter(Boolean)
    .map((x) => (/[.!?…:"”»]$/.test(x) ? x : x + ".")).join("\n\n");
  s = s.replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/&#39;/g, "'");
  return s.length > MAX_ZNAKOVA ? s.slice(0, s.lastIndexOf(".", MAX_ZNAKOVA) + 1) : s;
}

async function limitOk(env, n) {
  const dan = new Date().toLocaleDateString("en-CA", { timeZone: TZ });
  const k = `_limit/${dan}.json`;
  const o = await env.ZVUK.get(k);
  const bilo = o ? (await o.json()).znakova || 0 : 0;
  const max = parseInt(env.DNEVNI_LIMIT || "10000", 10);
  if (bilo + n > max) return false;
  await env.ZVUK.put(k, JSON.stringify({ znakova: bilo + n }));
  return true;
}

async function posalji(obj, req) {
  const h = { "Content-Type": "audio/mpeg", "Accept-Ranges": "bytes", "Cache-Control": "public, max-age=86400", "Access-Control-Allow-Origin": SAJT };
  const size = obj.size;
  const range = req.headers.get("Range");
  if (range) {
    const m = /bytes=(\d*)-(\d*)/.exec(range);
    if (m) {
      const start = m[1] ? parseInt(m[1], 10) : Math.max(0, size - parseInt(m[2], 10));
      const end = m[1] && m[2] ? Math.min(parseInt(m[2], 10), size - 1) : size - 1;
      const dio = await obj.bucket.get(obj.key, { range: { offset: start, length: end - start + 1 } });
      return new Response(dio.body, { status: 206, headers: Object.assign(h, { "Content-Range": `bytes ${start}-${end}/${size}`, "Content-Length": String(end - start + 1) }) });
    }
  }
  const ceo = await obj.bucket.get(obj.key);
  return new Response(ceo.body, { status: 200, headers: Object.assign(h, { "Content-Length": String(size) }) });
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === "OPTIONS") return odg(null, 204, { "Access-Control-Allow-Methods": "GET, HEAD", "Access-Control-Allow-Headers": "Range" });
    if (req.method !== "GET" && req.method !== "HEAD") return odg("", 405);
    const put = (url.searchParams.get("u") || "").replace(/^\/+/, "");
    if (!/^vesti\/[a-z0-9-]+\.html$/.test(put)) return odg("los zahtev", 400);
    const kljuc = "tv/" + put.replace(/^vesti\//, "").replace(/\.html$/, "") + ".mp3"; // tv/: snimci u glasu Prestonica TV (20.12.2026); stari v4/ se ne puštaju
    const ima = await env.ZVUK.head(kljuc);
    if (ima) return posalji({ bucket: env.ZVUK, key: kljuc, size: ima.size }, req);

    if (!env.ELEVENLABS_KEY) return odg("nije podešeno", 503);
    const s = await tekst(put);
    if (s.length < 40) return odg("nema teksta", 404);
    if (!(await limitOk(env, s.length))) return odg("dnevni limit", 429);

    let r = null;
    for (const model of ["eleven_v4", "eleven_v3", "eleven_multilingual_v2"]) {
      r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${GLAS}?output_format=mp3_44100_128`, {
        method: "POST",
        headers: { "xi-api-key": env.ELEVENLABS_KEY, "Content-Type": "application/json", Accept: "audio/mpeg" },
        body: JSON.stringify(Object.assign({ text: s, model_id: model, voice_settings: { stability: 0.45, similarity_boost: 0.85, style: 0.3, use_speaker_boost: true } }, model === "eleven_multilingual_v2" ? {} : { language_code: "sr" })),
      }).catch(() => null);
      if (r && r.ok) break;
    }
    if (!r || !r.ok) return odg("glas nije dostupan", 502);
    const buf = await r.arrayBuffer();
    await env.ZVUK.put(kljuc, buf, { httpMetadata: { contentType: "audio/mpeg" }, customMetadata: { znakova: String(s.length), napravljeno: new Date().toISOString() } });
    return posalji({ bucket: env.ZVUK, key: kljuc, size: buf.byteLength }, req);
  },
};
