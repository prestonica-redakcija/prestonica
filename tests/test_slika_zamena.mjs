// Slika koja ne stigne: umanjena sa Vikimedije se jednom traži kao original, a čim zamena stigne, slika se i vidi.
// Pokretanje: node tests/test_slika_zamena.mjs
import { readFileSync } from "node:fs";
import assert from "node:assert";

const js = readFileSync(new URL("../static/app.js", import.meta.url), "utf8");
const od = js.indexOf("/* Prestiž v5: slika koja ne stigne"), kod = js.slice(od, js.indexOf("})();", od) + 5);
assert(od > 0);

class Klase extends Set { remove(k) { this.delete(k); } contains(k) { return this.has(k); } }
function slika(src) {
  const kutija = { classList: new Klase(["card-ph"]) };
  const i = { tagName: "IMG", src, currentSrc: src, dataset: {}, style: {}, classList: new Klase(), parentNode: kutija, parentElement: kutija, complete: false, naturalWidth: 0,
    getAttribute: () => i.src, removeAttribute() {},
    closest: s => (s === ".img-x" ? kutija.classList.has("img-x") : s.includes(".card-ph")) ? kutija : null };
  return i;
}
const sluša = {}, images = [];
new Function("document", "addEventListener", kod)({ images, readyState: "loading", addEventListener: (t, f) => { sluša[t] = f; } }, () => {});
function javi(t, i) { let stalo = false; sluša[t]({ target: i, stopImmediatePropagation() { stalo = true; } }); return stalo; }
function stigla(i) { i.currentSrc = i.src; i.naturalWidth = 1500; javi("load", i); }

const ORIG = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Slika.jpg";
for (const domen of ["upload", "thumb"]) {
  const i = slika(`https://${domen}.wikimedia.org/wikipedia/commons/thumb/a/ab/Slika.jpg/960px-Slika.jpg?utm_source=x`);
  assert(javi("error", i), "prvi put: ostale zamene čekaju");
  assert.equal(i.src, ORIG);
  assert(!i.parentNode.classList.has("img-x"));
  i.currentSrc = i.src;
  assert(!javi("error", i), "ni original nije stigao: ide zamena");
  assert(i.parentNode.classList.has("img-x"));
  stigla(i);
  assert(!i.parentNode.classList.has("img-x"), "slika koja je stigla mora da se vidi");
}
// pala je pre nego što je skripta stigla
const rana = Object.assign(slika(ORIG.replace("commons/", "commons/thumb/") + "/960px-Slika.jpg"), { complete: true });
images.push(rana); sluša.DOMContentLoaded();
assert.equal(rana.src, ORIG);
// ostali izvori: odmah zamena, a ako ipak stigne druga adresa, slika se vidi
const yt = slika("https://i.ytimg.com/vi/abc/maxresdefault.jpg");
assert(!javi("error", yt)); assert(yt.parentNode.classList.has("img-x"));
yt.src = "https://i.ytimg.com/vi/abc/hqdefault.jpg"; stigla(yt);
assert(!yt.parentNode.classList.has("img-x"));
console.log("zamena slike: u redu");
