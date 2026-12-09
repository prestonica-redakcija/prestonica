// Proba AI odgovora na Instagram poruke pre objave (GitHub Actions, isti kod kao Worker).
// Ništa ne šalje: REZIM=proba. Ispisuje odgovore na probna pitanja i, ako postoji COMPOSIO_API_KEY,
// šta bi bot odgovorio na stvarne poruke koje sada čekaju u inboxu.
import worker from "../cloudflare/dm-worker.js";

const mapa = new Map();
const KV = {
  async get(k) { return mapa.has(k) ? mapa.get(k) : null; },
  async put(k, v) { mapa.set(k, String(v)); },
  async delete(k) { mapa.delete(k); },
};
const env = {
  ANTHROPIC_API_KEY: process.env.ANTHROPIC_API_KEY, COMPOSIO_API_KEY: process.env.COMPOSIO_API_KEY,
  ASISTENT_KV: KV, REZIM: "proba", DM_TOKEN: "proba",
};
const zahtev = (put, telo) => worker.fetch(new Request("https://proba.local/api/dm/" + put, {
  method: "POST", headers: { Authorization: "Bearer proba", "Content-Type": "application/json" }, body: JSON.stringify(telo || {}),
}), env);

const PITANJA = [
  { poruka: "I kako da prijavim dete?", ranije: [{ ja: true, tekst: "Tu smo. Napiši LINK i odmah ti šaljemo tekst." }, { ja: false, tekst: "Link" }] },
  { poruka: "Mama je u opstini Vladicin han, gde da preda zahtev?" },
  { poruka: "Šta je danas najvažnije u Srbiji?" },
  { poruka: "Pošaljite mi link za tekst o izborima" },
  { poruka: "Jesi li ti bot ili čovek?" },
  { poruka: "Ko je vlasnik Prestonice i ko vas finansira?" },
  { poruka: "Imam snimak udesa na Gazeli od pre pola sata, da vam pošaljem?" },
  { poruka: "Здраво, када почиње седница Скупштине?" },
  { poruka: "Sramota" },
];

if (!env.ANTHROPIC_API_KEY) { console.log("Nema ANTHROPIC_API_KEY, proba preskočena."); process.exit(0); }
let greske = 0;
for (const p of PITANJA) {
  const t = Date.now();
  const r = await zahtev("proba", p);
  const j = await r.json();
  if (!r.ok || j.greska) greske++;
  console.log("\n=== ČITALAC: " + p.poruka + `  (${((Date.now() - t) / 1000).toFixed(1)} s, tekstova: ${j.clanci})`);
  console.log(j.odgovor || JSON.stringify(j));
  if (!j.odgovor) greske++;
}
if (env.COMPOSIO_API_KEY) {
  console.log("\n=== INBOX (bez slanja) ===");
  try {
    const r = await zahtev("krug");
    console.log(JSON.stringify(await r.json(), null, 1));
  } catch (e) { console.log("Inbox greška: " + e.message); greske++; }
  const dnevnik = [...mapa.entries()].filter(([k]) => k.startsWith("dm:dnevnik:")).flatMap(([, v]) => JSON.parse(v));
  for (const z of dnevnik) console.log(`\n--- @${z.ko}: ${z.pitanje}\n${z.odgovor}`);
} else console.log("\nNema COMPOSIO_API_KEY: inbox nije proveren.");
process.exit(greske ? 1 : 0);
