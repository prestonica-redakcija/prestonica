// Statistika: razvrstavanje posetilaca (čovek, robot, ti, nejasno) nad pravim SQLite-om.
// Pokretanje: node --experimental-sqlite tests/test_statistika.mjs
import { DatabaseSync } from "node:sqlite";
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert";

const f = join(mkdtempSync(join(tmpdir(), "stat-")), "w.mjs");
writeFileSync(f, readFileSync(new URL("../cloudflare/stat-worker.js", import.meta.url)));
const radnik = (await import(f)).default;

export function d1() {
  const db = new DatabaseSync(":memory:");
  const s = (sql, a = []) => ({
    bind: (...x) => s(sql, x),
    first: async () => db.prepare(sql).get(...a) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...a) }),
    run: async () => db.prepare(sql).run(...a),
  });
  return { prepare: (q) => s(q), exec: async (q) => db.exec(q), db };
}
export const DB = d1(), env = { DB, STAT_KLJUC: "1234", STAT_SO: "so" };
const UA = {
  iphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1",
  win: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143.0 Safari/537.36",
  linux: "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/143.0 Safari/537.36",
  mac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15",
};
let br = 0;
export async function zovi(put, { ip = "1.1.1.1", ua = "iphone", cf = {}, telo, kljuc } = {}) {
  const cekaj = [];
  const req = new Request("https://prestonica.rs/api/stat" + put, {
    method: telo ? "POST" : "GET", body: telo ? JSON.stringify(telo) : undefined,
    headers: { "User-Agent": UA[ua] || ua, "CF-Connecting-IP": ip, ...(kljuc ? { "X-Kljuc": kljuc } : {}) },
  });
  Object.defineProperty(req, "cf", { value: { country: "RS", city: "Beograd", asn: 8400, ...cf } });
  const r = await radnik.fetch(req, env, { waitUntil: (p) => cekaj.push(p) });
  await Promise.all(cekaj);
  return r;
}
export async function poseta(o = {}) {
  const id = "test" + String(++br).padStart(8, "0");
  await zovi("/v", { ...o, telo: { id, p: "/kraj.html", n: "Kako je glasao tvoj kraj", w: 1200, r: "", ...o.telo } });
  if (o.sek) await zovi("/x", { ...o, telo: { id, sek: o.sek, dub: 80 } });
  return id;
}
const razlog = (id) => DB.db.prepare("SELECT razlog r FROM pregledi WHERE id=?").get(id)?.r;

const a = await poseta({ ip: "10.0.0.1" });
assert.equal(razlog(a), "nejasno:bez-traga");
await zovi("/x", { telo: { id: a, sek: 40, dub: 90 } });
assert.equal(razlog(a), "covek:vreme");
const b = await poseta({ ip: "10.0.0.2", telo: { c: "abcdefabcdef12", dn: 1 } });
assert.equal(razlog(b), "covek:kolacic");
assert.equal(razlog(await poseta({ ip: "10.0.0.3", ua: "linux", cf: { country: "BR" } })), "robot:linux");
assert.equal(razlog(await poseta({ ip: "10.0.0.4", ua: "linux", sek: 30 })), "nejasno:linux");
assert.equal(razlog(await poseta({ ip: "10.0.0.5", ua: "mac", cf: { country: "CN" }, sek: 30 })), "robot:kina");
let z; for (let i = 0; i < 25; i++) z = await poseta({ ip: "10.0.0.6", ua: "win", telo: { p: "/v" + i } });
assert.equal(razlog(z), "robot:masovno");
const ja = await poseta({ ip: "10.0.0.7", ua: "mac", telo: { j: 1 }, sek: 20 });
assert.equal(razlog(ja), "ti:uredjaj");
const dc = await poseta({ ip: "10.0.0.8", cf: { asn: 16509 } });
assert.equal(razlog(dc), undefined, "data centar se ne upisuje");

// ručna oznaka, preko kolačića važi i za drugu sesiju istog čitaoca, i može da se poništi
const ses = DB.db.prepare("SELECT sesija s FROM pregledi WHERE id=?").get(b).s;
assert.equal((await zovi("/oznaci", { telo: { sesija: ses, vrsta: "ti" } })).status, 401);
assert.equal((await zovi("/oznaci", { kljuc: "1234", telo: { sesija: ses, vrsta: "ti" } })).status, 200);
assert.equal(razlog(b), "ti:rucno");
const b2 = await poseta({ ip: "10.9.9.9", sek: 9, telo: { c: "abcdefabcdef12", dn: 2 } });
assert.equal(razlog(b2), "ti:rucno");
await zovi("/oznaci", { kljuc: "1234", telo: { sesija: ses, vrsta: "" } });
assert.equal(razlog(b), "covek:kolacic");
assert.equal(razlog(b2), "covek:vreme");
assert.equal((await zovi("/oznaci", { kljuc: "1234", telo: { sesija: "x", vrsta: "ti" } })).status, 503);

const iz = async (ko) => (await zovi("/izvestaj?od=0&do=" + (Date.now() + 1000) + (ko ? "&ko=" + ko : ""), { kljuc: "1234" })).json();
const lj = await iz(), sv = await iz("sve");
assert.equal(lj.ukupno.u, 3);
assert.equal(sv.ukupno.u, 8);
assert.deepEqual(Object.fromEntries(lj.vrste.map((x) => [x.k, x.u])), { covek: 3, nejasno: 1, robot: 3, ti: 1 });
assert.equal(lj.zbir.v, sv.ukupno.v);
assert.equal(lj.zbir.ljudi, lj.ukupno.v);
assert.equal((await zovi("/posetioci")).status, 401);
const po = await (await zovi("/posetioci?vrsta=robot&do=" + (Date.now() + 1000), { kljuc: "1234" })).json();
assert.equal(po.posetioci.length, 3);
assert.equal((await (await zovi("/uzivo", { kljuc: "1234" })).json()).aktivni, 4);
console.log("statistika: sve provere prolaze");
