(function () {
  "use strict";
  var ROOT = document.documentElement.getAttribute("data-root") || "";
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };

  /* ---------- relativno vreme ---------- */
  var MON = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec"];
  function rel(iso, abs) {
    var d = new Date(iso), s = (Date.now() - d.getTime()) / 1000;
    if (isNaN(s)) return "";
    var hm = ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2);
    if (abs) return s < 86400 && new Date().getDate() === d.getDate() ? hm : d.getDate() + ". " + MON[d.getMonth()] + " " + hm;
    if (s < 60) return "upravo";
    if (s < 3600) return "pre " + Math.floor(s / 60) + " min";
    if (s < 86400) return "pre " + Math.floor(s / 3600) + " h";
    if (s < 172800) return "juče " + hm;
    return d.getDate() + ". " + MON[d.getMonth()];
  }
  function tickTimes() { $$("[data-t]").forEach(function (el) { var v = rel(el.getAttribute("data-t"), el.hasAttribute("data-abs")); if (v) el.textContent = v; }); }
  tickTimes(); setInterval(tickTimes, 60000);

  /* ---------- zaglavlje i progres ---------- */
  var gut = document.querySelector(".gutters"), wide = window.matchMedia ? window.matchMedia("(min-width: 1680px)") : null, mast = $("#mast"), tb = document.querySelector(".topbar"), prog = $("#progress"), art = $("[data-article]");
  var mobile = window.matchMedia ? window.matchMedia("(max-width: 620px)") : null, navEl = mast && mast.querySelector(".nav"), navStuck = false;
  var navTop = 0; try { navTop = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--sat")) || 0; } catch (e) {}
  function onScroll() {
    if (mast) {
      if (mobile && mobile.matches) {
        if (mast.classList.contains("scrolled")) mast.classList.remove("scrolled"); if (tb) tb.style.opacity = "";
        if (navEl) { var st = navEl.getBoundingClientRect().top <= navTop + 54.5 && window.scrollY > 0; if (st !== navStuck) { navStuck = st; navEl.classList.toggle("stuck", st); } }
      } else { const y = window.scrollY; mast.classList.toggle("senka", y > 4); if (tb) tb.style.opacity = String(Math.max(0, 1 - y / 38)); }
    }
    if (prog && art) {
      var r = art.getBoundingClientRect(), h = art.offsetHeight - window.innerHeight;
      prog.style.width = Math.max(0, Math.min(100, (-r.top / Math.max(1, h)) * 100)) + "%";
    }
  }
  window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
  /* telefon: kad veliki logo ode sa ekrana, odozgo glatko uđe traka sa imenom i pretragom (samo transform, bez pomeranja stranice) */
  var mbar = $("#mbar"), bigLogo = mast && mast.querySelector(".logo");
  if (mbar && bigLogo && "IntersectionObserver" in window) {
    new IntersectionObserver(function (en) {
      var on = !en[0].isIntersecting && en[0].boundingClientRect.top < 0;
      if (mbar.classList.contains("on") !== on) { mbar.classList.toggle("on", on); if (on) mbar.removeAttribute("inert"); else mbar.setAttribute("inert", ""); }
    }, { rootMargin: "-24px 0px 0px 0px", threshold: 0 }).observe(bigLogo);
  }

  /* ---------- toast ---------- */
  var toastEl = $("#toast"), toastT;
  function toast(msg) { if (!toastEl) return; toastEl.textContent = msg; toastEl.classList.add("show"); clearTimeout(toastT); toastT = setTimeout(function () { toastEl.classList.remove("show"); }, 2200); }

  /* ---------- kopiraj link ---------- */
  $$("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var url = location.href;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { toast("Link je kopiran"); }, function () { fallbackCopy(url); });
      } else fallbackCopy(url);
    });
  });
  function fallbackCopy(url) {
    var i = document.createElement("input"); i.value = url; document.body.appendChild(i); i.select();
    try { document.execCommand("copy"); toast("Link je kopiran"); } catch (e) { toast("Kopirajte link iz adresne trake"); }
    i.remove();
  }

  /* ---------- prozori (overlay) ---------- */
  var lastFocus = null;
  function openOv(id, focusSel) {
    var ov = document.getElementById(id); if (!ov) return;
    lastFocus = document.activeElement; ov.hidden = false; document.body.style.overflow = "hidden";
    var f = focusSel ? $(focusSel, ov) : null; if (f) setTimeout(function () { f.focus(); }, 30);
  }
  function closeOv(ov) { ov.hidden = true; document.body.style.overflow = ""; if (lastFocus) lastFocus.focus(); }
  $$(".overlay").forEach(function (ov) {
    ov.addEventListener("click", function (e) { if (e.target === ov || e.target.closest("[data-close]")) closeOv(ov); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") $$(".overlay").forEach(function (ov) { if (!ov.hidden) closeOv(ov); });
    var tag = (e.target.tagName || "").toLowerCase();
    if (e.key === "/" && tag !== "input" && tag !== "textarea" && tag !== "select") {
      e.preventDefault();
      var vis = $$("[data-live-search] input").filter(function (i) { return i.offsetParent !== null; })[0];
      if (vis) vis.focus(); else openOv("search-overlay", "#ov-q");
    }
  });
  $$("[data-open-search]").forEach(function (b) { b.addEventListener("click", function () { openOv("search-overlay", "#ov-q"); }); });
  $$("[data-open-news]").forEach(function (b) { b.addEventListener("click", function () { openOv("news-overlay", "#nl-email"); }); });

  /* ---------- newsletter ---------- */
  var nl = $("#nl-form");
  if (nl) nl.addEventListener("submit", function (e) {
    e.preventDefault();
    var em = $("#nl-email").value.trim(), msg = $("#nl-msg");
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em)) { msg.textContent = "Upišite ispravnu e-adresu, npr. ime@domen.rs"; msg.style.color = "var(--brand)"; return; }
    var action = nl.getAttribute("data-action");
    if (!action) { msg.textContent = "Hvala! Prijave se otvaraju sa prvim izdanjem newslettera."; msg.style.color = "var(--ok)"; return; }
    var fd = new FormData(); fd.append("email", em);
    fetch(action, { method: "POST", body: fd, mode: "no-cors" }).then(function () {
      msg.textContent = "Prijava je poslata. Proverite sanduče i potvrdite adresu."; msg.style.color = "var(--ok)"; nl.reset();
    }).catch(function () { msg.textContent = "Prijava nije uspela. Pokušajte ponovo za minut."; msg.style.color = "var(--brand)"; });
  });

  /* ---------- deljenje ---------- */
  function shareUrl(path) {
    var root = document.documentElement.getAttribute("data-root") || "";
    try { var u = new URL(root + path, location.href); u.search = ""; return u.href; } catch (e) { return location.href; }
  }
  function doShare(net, path, title) {
    var url = shareUrl(path), U = encodeURIComponent(url), T = encodeURIComponent(title || document.title);
    var links = {
      x: "https://x.com/intent/post?text=" + T + "&url=" + U,
      facebook: "https://www.facebook.com/sharer/sharer.php?u=" + U,
      whatsapp: "https://wa.me/?text=" + T + "%20" + U,
      viber: "viber://forward?text=" + T + "%20" + U,
      telegram: "https://t.me/share/url?url=" + U + "&text=" + T,
      linkedin: "https://www.linkedin.com/sharing/share-offsite/?url=" + U,
      email: "mailto:?subject=" + T + "&body=" + T + "%0A%0A" + U
    };
    if (net === "copy") {
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(function () { toast("Link je kopiran"); }, function () { fallbackCopy(url); });
      else fallbackCopy(url);
      return;
    }
    if (net === "native") { if (navigator.share) navigator.share({ title: title, url: url }).catch(function () {}); return; }
    var l = links[net]; if (!l) return;
    if (net === "viber" || net === "email") { location.href = l; return; }
    window.open(l, "_blank", "noopener,width=620,height=560");
  }
  function wireShare(box) {
    $$("[data-net]", box).forEach(function (b) {
      if (b.hasAttribute("data-native") && navigator.share) b.hidden = false;
      b.addEventListener("click", function (e) { e.preventDefault(); e.stopPropagation(); doShare(b.getAttribute("data-net"), box.getAttribute("data-path"), box.getAttribute("data-title")); });
    });
  }
  $$("[data-share]").forEach(wireShare);
  var pop = null;
  function closePop() { if (pop) { pop.remove(); pop = null; } }
  $$("[data-share-pop]").forEach(function (b) {
    b.addEventListener("click", function (e) {
      e.preventDefault(); e.stopPropagation();
      var same = pop && pop._src === b; closePop(); if (same) return;
      var t = document.getElementById("share-tpl"), tpl = t && t.content.firstElementChild;
      if (!tpl) return;
      pop = document.createElement("div"); pop.className = "share-popover"; pop._src = b;
      var box = tpl.cloneNode(true); box.className = "share"; box.setAttribute("data-path", b.getAttribute("data-path")); box.setAttribute("data-title", b.getAttribute("data-title"));
      pop.appendChild(box); document.body.appendChild(pop); wireShare(box);
      var r = b.getBoundingClientRect(), w = pop.offsetWidth;
      pop.style.top = (window.scrollY + r.top - pop.offsetHeight - 10) + "px";
      pop.style.left = Math.max(12, Math.min(window.scrollX + r.right - w, window.scrollX + document.documentElement.clientWidth - w - 12)) + "px";
    });
  });
  document.addEventListener("click", function (e) { if (pop && !pop.contains(e.target)) closePop(); });
  window.addEventListener("scroll", closePop, { passive: true });
  if (location.hash.indexOf("#v-") === 0) {
    var tv = document.getElementById(location.hash.slice(1));
    if (tv) { tv.classList.add("vc-hl"); setTimeout(function () { tv.scrollIntoView({ block: "center" }); }, 200); }
  }

  /* ---------- YouTube plejer (učitava se tek na klik: brže i bez kolačića) ---------- */
  function playYt(el) {
    if (el.querySelector("iframe")) return;
    var f = document.createElement("iframe");
    f.src = "https://www.youtube-nocookie.com/embed/" + el.getAttribute("data-yt") + "?autoplay=1&rel=0&modestbranding=1&playsinline=1&fs=1";
    f.title = el.getAttribute("aria-label") || "YouTube video";
    f.setAttribute("allow", "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share; fullscreen");
    f.setAttribute("allowfullscreen", "");
    f.allowFullscreen = true;
    el.appendChild(f);
    el.classList.add("yt-on");
    var fs = document.createElement("button");
    fs.type = "button"; fs.className = "yt-fs"; fs.setAttribute("aria-label", "Ceo ekran"); fs.title = "Ceo ekran";
    fs.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    fs.addEventListener("click", function (e) {
      e.stopPropagation();
      var t = el, req = t.requestFullscreen || t.webkitRequestFullscreen || f.webkitEnterFullscreen;
      if (document.fullscreenElement || document.webkitFullscreenElement) { (document.exitFullscreen || document.webkitExitFullscreen).call(document); return; }
      if (req) req.call(t === el && !t.requestFullscreen && !t.webkitRequestFullscreen ? f : t);
    });
    el.appendChild(fs);
  }
  $$("[data-yt]").forEach(function (el) {
    el.addEventListener("click", function () { playYt(el); });
    el.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); playYt(el); } });
  });
  $$("[data-vk]").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.getAttribute("data-vk");
      $$("[data-vk]").forEach(function (x) { x.classList.toggle("on", x === b); });
      $$("#vid-all .vc").forEach(function (v) { v.hidden = !!k && v.getAttribute("data-vr") !== k; });
      $$("#vid-all .vid-day").forEach(function (d) { d.hidden = !d.querySelector(".vc:not([hidden])"); });
    });
  });

  /* ======================= PRETRAGA ======================= */
  var CYR = { "а":"a","б":"b","в":"v","г":"g","д":"d","ђ":"dj","е":"e","ж":"z","з":"z","и":"i","ј":"j","к":"k","л":"l","љ":"lj","м":"m","н":"n","њ":"nj","о":"o","п":"p","р":"r","с":"s","т":"t","ћ":"c","у":"u","ф":"f","х":"h","ц":"c","ч":"c","џ":"dz","ш":"s" };
  function fold(s) {
    s = (s || "").toLowerCase();
    var o = "";
    for (var i = 0; i < s.length; i++) { var c = s[i]; o += CYR[c] !== undefined ? CYR[c] : c; }
    return o.replace(/đ/g, "dj").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9"\-\s]/g, " ").replace(/\s+/g, " ").trim();
  }
  var IDX = null, loading = null;
  function loadIndex() {
    if (IDX) return Promise.resolve(IDX);
    if (loading) return loading;
    loading = fetch(ROOT + "search.json").then(function (r) { return r.json(); }).then(function (d) {
      d.forEach(function (x) {
        x._t = fold(x.t); x._l = fold(x.l); x._b = fold(x.b); x._g = fold((x.g || []).join(" ") + " " + (x.p || []).join(" "));
        x._s = fold((x.src || []).join(" ")); x._all = " " + [x._t, x._l, x._g, x._s, x._b].join(" ") + " ";
        x._time = new Date(x.d).getTime();
      });
      IDX = d; return d;
    });
    return loading;
  }
  function parseQ(q) {
    var phrases = [], neg = [], terms = [];
    q = q.replace(/"([^"]+)"/g, function (_, p) { var f = fold(p); if (f) phrases.push(f); return " "; });
    fold(q).split(" ").forEach(function (w) {
      if (!w) return;
      if (w[0] === "-" && w.length > 1) neg.push(w.slice(1).replace(/-/g, ""));
      else { w = w.replace(/^-+|-+$/g, ""); if (w) terms.push(w); }
    });
    return { terms: terms, phrases: phrases, neg: neg };
  }
  function wordHit(field, t) {
    if (!field) return 0;
    if ((" " + field + " ").indexOf(" " + t + " ") >= 0) return 2;
    if ((" " + field).indexOf(" " + t) >= 0) return 1.4;
    if (t.length >= 4 && field.indexOf(t) >= 0) return 0.6;
    return 0;
  }
  function score(x, P) {
    var s = 0, i, t, h, miss = 0;
    for (i = 0; i < P.neg.length; i++) if (x._all.indexOf(P.neg[i]) >= 0) return -1;
    for (i = 0; i < P.phrases.length; i++) { if (x._all.indexOf(" " + P.phrases[i]) < 0) return -1; s += x._t.indexOf(P.phrases[i]) >= 0 ? 14 : 7; }
    for (i = 0; i < P.terms.length; i++) {
      t = P.terms[i];
      h = wordHit(x._t, t) * 6 + wordHit(x._g, t) * 4 + wordHit(x._l, t) * 3 + wordHit(x._s, t) * 3 + wordHit(x._b, t) * 1;
      if (!h) miss++;
      s += h;
    }
    if (P.terms.length && miss === P.terms.length) return -1;
    if (miss) s *= 0.35;  // nisu pronađene sve reči: niže rangiranje
    var ageD = (Date.now() - x._time) / 864e5;
    return s * (1 + 0.5 / (1 + ageD / 3));
  }
  function esc(s) { return (s || "").replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function highlight(text, P) {
    var words = P.terms.concat(P.phrases).filter(function (w) { return w.length > 1; });
    if (!words.length) return esc(text);
    var src = text, f = fold(src), marks = [];
    // poravnanje: fold zadržava dužinu osim za đ/dž/lj/nj; za te slučajeve radimo po rečima
    var orig = src.split(/(\s+)/), out = "";
    orig.forEach(function (tok) {
      var ft = fold(tok), hit = words.some(function (w) { return w.indexOf(" ") < 0 ? ft.indexOf(w) === 0 : false; });
      out += hit ? "<mark>" + esc(tok) + "</mark>" : esc(tok);
    });
    return out;
  }
  function secName(k) {
    if (k === "video") return "Video";
    var el = $('.nav-a.r-' + k); return el ? el.textContent.trim() : (k === "analiza" ? "Analiza" : k);
  }
  function search(q, opts) {
    opts = opts || {};
    var P = parseQ(q), now = Date.now();
    var empty = !P.terms.length && !P.phrases.length;
    return IDX.map(function (x) {
      if (opts.s) { if (opts.s === "analiza") { if (x.k === "vest") return null; } else if (x.s !== opts.s || x.k !== "vest") return null; }
      if (opts.h && now - x._time > opts.h * 3600e3) return null;
      if (opts.src && (x.src || []).indexOf(opts.src) < 0) return null;
      var sc = empty ? 1 : score(x, P);
      return sc > 0 ? { x: x, s: sc } : null;
    }).filter(Boolean).sort(function (a, b) {
      if (opts.sort === "new" || (empty && opts.sort !== "old")) return b.x._time - a.x._time;
      if (opts.sort === "old") return a.x._time - b.x._time;
      return b.s - a.s;
    });
  }

  // brza pretraga u prozoru
  var ovq = $("#ov-q"), ovr = $("#ov-results"), ovForm = $("#ov-form"), sel = -1;
  if (ovq) {
    ovq.addEventListener("focus", loadIndex);
    ovq.addEventListener("input", function () {
      var q = ovq.value.trim(); sel = -1;
      if (q.length < 2) { ovr.innerHTML = ""; return; }
      loadIndex().then(function () {
        var res = search(q).slice(0, 7), P = parseQ(q);
        if (!res.length) { ovr.innerHTML = '<p class="ov-hint">Nema rezultata za „' + esc(q) + '“. Probajte deo reči ili drugi pojam.</p>'; return; }
        ovr.innerHTML = res.map(function (r) {
          var x = r.x;
          return '<a href="' + ROOT + x.u + '"><img src="' + (x.i.indexOf("http") === 0 ? x.i : ROOT + x.i) + '" alt="" loading="lazy" onerror="this.removeAttribute(\'src\');this.className=\'ls-noimg\'"><span><b>' + highlight(x.t, P) + "</b><small>" + secName(x.k === "vest" ? x.s : x.k === "video" ? "video" : "analiza") + " · " + rel(x.d) + " · " + esc((x.src || []).slice(0, 2).join(", ")) + "</small></span></a>";
        }).join("") + '<a class="btn btn-ghost ov-all" href="' + ROOT + "pretraga.html?q=" + encodeURIComponent(q) + '">Svi rezultati i filteri →</a>';
      });
    });
    ovq.addEventListener("keydown", function (e) {
      var links = $$("a", ovr); if (!links.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault(); sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
        links.forEach(function (l, i) { l.classList.toggle("sel", i === sel); }); links[sel].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && sel >= 0) { e.preventDefault(); location.href = links[sel].href; }
    });
  }

  // pretraga u zaglavlju: kuca se odmah u polju, rezultati padaju ispod (bez velikog prozora)
  $$("[data-live-search]").forEach(function (f) {
    var inp = $("input", f), drop = $(".ls-drop", f), lsel = -1, deb;
    if (!inp || !drop) return;
    function hide() { drop.hidden = true; drop.innerHTML = ""; lsel = -1; f.classList.remove("open"); }
    function render() {
      var q = inp.value.trim(); lsel = -1;
      if (q.length < 2) { hide(); return; }
      loadIndex().then(function () {
        if (inp.value.trim() !== q) return;
        var res = search(q).slice(0, 6), P = parseQ(q);
        drop.innerHTML = (res.length ? res.map(function (r) {
          var x = r.x;
          return '<a href="' + ROOT + x.u + '"><img src="' + (x.i.indexOf("http") === 0 ? x.i : ROOT + x.i) + '" alt="" loading="lazy" onerror="this.removeAttribute(\'src\');this.className=\'ls-noimg\'"><span><b>' + highlight(x.t, P) + "</b><small>" + secName(x.k === "vest" ? x.s : x.k === "video" ? "video" : "analiza") + " · " + rel(x.d) + "</small></span></a>";
        }).join("") : '<p class="ls-empty">Nema rezultata za „' + esc(q) + '“.</p>') +
          '<a class="ls-all" href="' + ROOT + "pretraga.html?q=" + encodeURIComponent(q) + '">Svi rezultati i filteri →</a>';
        drop.hidden = false; f.classList.add("open");
      }).catch(function () {});
    }
    inp.addEventListener("focus", function () { loadIndex(); if (inp.value.trim().length >= 2) render(); });
    inp.addEventListener("input", function () { clearTimeout(deb); deb = setTimeout(render, 90); });
    inp.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { hide(); inp.blur(); return; }
      var links = $$("a", drop); if (drop.hidden || !links.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault(); lsel = (lsel + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
        links.forEach(function (l, i) { l.classList.toggle("sel", i === lsel); }); links[lsel].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && lsel >= 0) { e.preventDefault(); location.href = links[lsel].href; }
    });
    f.addEventListener("submit", function (e) { if (!inp.value.trim()) { e.preventDefault(); inp.focus(); } });
    document.addEventListener("click", function (e) { if (!f.contains(e.target)) hide(); });
  });

  // stranica pretrage
  var page = $("[data-search-page]");
  if (page) {
    var qi = $("#sp-q"), list = $("#sp-results"), status = $("#sp-status"), more = $("#sp-more"), teme = $("#sp-teme");
    var state = { s: "", h: 0, src: "", sort: "rel", shown: 20 };
    try {
      var params = new URLSearchParams(location.search);
      qi.value = params.get("q") || ""; state.s = params.get("s") || "";
    } catch (e) {}
    function setChip() { $$("[data-f-s]").forEach(function (c) { c.classList.toggle("on", c.getAttribute("data-f-s") === state.s); }); }
    function run() {
      loadIndex().then(function () {
        var q = qi.value.trim(), P = parseQ(q);
        var res = search(q, state);
        if (teme) teme.hidden = !!q;
        status.textContent = q ? (res.length ? "Pronađeno " + res.length + (res.length === 1 ? " tekst" : res.length < 5 ? " teksta" : " tekstova") + " za „" + q + "“" : "Nema rezultata za „" + q + "“. Probajte kraći pojam ili uklonite filtere.")
                               : res.length + " tekstova u arhivi";
        list.innerHTML = res.slice(0, state.shown).map(function (r) {
          var x = r.x, cls = "r-" + (x.k === "vest" || x.k === "video" ? x.s : "analiza");
          return '<li class="res ' + cls + '"><a href="' + ROOT + x.u + '"><span class="res-th"><img src="' + (x.i.indexOf("http") === 0 ? x.i : ROOT + x.i) + '" alt="" loading="lazy"></span><span><span class="res-meta"><b>' +
            secName(x.k === "vest" ? x.s : x.k === "video" ? "video" : "analiza") + "</b><span>" + rel(x.d) + "</span><span>" + esc((x.src || []).slice(0, 3).join(", ")) + "</span></span><h3>" + highlight(x.t, P) + "</h3><p>" + highlight(x.l, P) + "</p></span></a></li>";
        }).join("");
        more.hidden = res.length <= state.shown;
        try { var u = new URL(location.href); if (q) u.searchParams.set("q", q); else u.searchParams.delete("q"); history.replaceState(null, "", u.pathname + u.search); } catch (e) {}
      }).catch(function () { status.textContent = "Pretraga trenutno nije dostupna. Osvežite stranicu."; });
    }
    loadIndex().then(function (d) {
      var srcs = {}; d.forEach(function (x) { (x.src || []).forEach(function (s) { srcs[s] = (srcs[s] || 0) + 1; }); });
      var selEl = $("#sp-src");
      Object.keys(srcs).sort().forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s + " (" + srcs[s] + ")"; selEl.appendChild(o); });
    });
    var deb;
    qi.addEventListener("input", function () { clearTimeout(deb); state.shown = 20; deb = setTimeout(run, 140); });
    $("#sp-form").addEventListener("submit", function (e) { e.preventDefault(); run(); });
    $$("[data-f-s]").forEach(function (c) { c.addEventListener("click", function () { state.s = c.getAttribute("data-f-s"); state.shown = 20; setChip(); run(); }); });
    $("#sp-period").addEventListener("change", function (e) { state.h = +e.target.value; state.shown = 20; run(); });
    $("#sp-src").addEventListener("change", function (e) { state.src = e.target.value; state.shown = 20; run(); });
    $("#sp-sort").addEventListener("change", function (e) { state.sort = e.target.value; run(); });
    more.addEventListener("click", function () { state.shown += 20; run(); });
    $$("[data-q]").forEach(function (b) { b.addEventListener("click", function () { qi.value = b.getAttribute("data-q"); run(); qi.focus(); }); });
    setChip(); run(); if (!qi.value) qi.focus();
  }

  /* ======================= AI ASISTENT "Pitaj Prestonicu" =======================
     Pregledač sam bira naše tekstove (search.json) i šalje ih servisu /api/asistent (Cloudflare Worker),
     koji odgovara uz oznake [n]. Ako servis ne radi ili je limit pun, prikazujemo naše tekstove o temi. */
  (function () {
    var box = $("#pa"); if (!box) return;
    var API = box.getAttribute("data-api") || "/api/asistent";
    var fab = $("#pa-fab"), panel = $("#pa-panel"), log = $("#pa-log"), form = $("#pa-form"), qi = $("#pa-q"), scrim = $(".pa-scrim", box);
    var KEY = "prestonica_asistent_v1", busy = false, opened = false, hideT = null;
    var st = { msgs: [], art: null };
    var mqPhone = window.matchMedia ? window.matchMedia("(max-width: 620px)") : null;
    var mqRed = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
    var STARTERI = ["Šta je danas najvažnije?", "Šta se dešava u Skupštini?", "Objasni mi izbore 27. decembra", "Kakvo je vreme u Beogradu?"];
    var STARTERI_ART = ["Sažmi mi ovaj tekst u tri rečenice", "Koja je pozadina ove priče?", "Ko su ključni akteri i šta kažu?"];
    var STOP = {};
    ("sta sto je su se si sam smo ste bi bih bismo ce cu ces cemo cete u na i a o od do za sa s da li ne ni nije jos vec samo sve svi svega ali ili pa te to ta taj ti tu ovo ova ovaj ove ovi ono ona on oni one mi me mene meni nas nam vi vas vam ja ga ih im mu joj " +
     "kako koji koja koje kojih kome koga ko kad kada gde zasto zbog kakvo kakav kakva kakve koliko kolika moze mogu mozes treba trebalo hocu zelim znam znati saznati zanima zanimaju reci kazi objasni objasnite molim pitam pitanje " +
     "danas juce sutra sada sad trenutno najnovije najnovija najnoviji najvaznije najvazniji najvaznija novo nova novi novosti vest vesti desava desavaju dogadja dogadjaju bilo bio bila biti ima imaju iz ka kod pre posle bez kroz oko po pod nad prema izmedju " +
     "neki neka neko nesto nista sta-je mnogo malo vise manje vrlo jako baš bas eto evo ovde tamo tome tim tom toga ovog ovoj ovom ovim njegov njen njihov svoj svoje svog").split(" ").forEach(function (w) { STOP[w] = 1; });

    function save() { try { sessionStorage.setItem(KEY, JSON.stringify({ msgs: st.msgs.slice(-20), art: st.art })); } catch (e) {} }
    function load() { try { var d = JSON.parse(sessionStorage.getItem(KEY) || "null"); if (d && Array.isArray(d.msgs)) { st.msgs = d.msgs; st.art = d.art || null; } } catch (e) {} }
    function nema(t) { return String(t || "").replace(/\s*[—―]\s*/g, ", ").replace(/–/g, "-"); }
    function href(u) { return /^https?:/.test(u) ? u : ROOT + u; }
    function secOf(x) { return x._sec || (x.k === "vest" ? secName(x.s) : x.k === "video" ? "Video" : "Analiza"); }

    /* --- izbor tekstova --- */
    function stem(w) { return w.length >= 7 ? w.slice(0, -2) : w.length >= 5 ? w.slice(0, -1) : w; }
    function upit(q) {
      return fold(q).replace(/["\-]/g, " ").split(" ").filter(function (w) { return w && (w.length > 1 || /\d/.test(w)) && !STOP[w]; }).map(stem).join(" ");
    }
    function svez(q) { return /danas|najnovij|najvazn|novo|desava|aktueln|ovih dana|jutros|veceras/.test(fold(q)); }
    function izaberi(q) {
      var out = [], seen = {}, uq = upit(q);
      function dodaj(x) { if (x && !seen[x.u] && out.length < 10) { seen[x.u] = 1; out.push(x); } }
      if (st.art) dodaj(st.art);
      if (uq) search(uq).slice(0, 8).forEach(function (r) { dodaj(r.x); });
      if (!uq || svez(q) || out.length < 3) IDX.filter(function (x) { return x.k === "vest"; }).sort(function (a, b) { return b._time - a._time; }).slice(0, 6).forEach(dodaj);
      return out;
    }
    function zaSlanje(x, i) {
      return { n: i + 1, naslov: x.t, lead: (x.l || "").slice(0, 480), url: x.u, datum: x.d, rubrika: secOf(x), izvori: (x.src || []).slice(0, 5), odlomak: (x._full || x.b || "").slice(0, x._full ? 1500 : 600) };
    }
    function bajtova(o) { try { return new Blob([JSON.stringify(o)]).size; } catch (e) { return JSON.stringify(o).length * 2; } }
    function stanje() {
      var p = [], t = $("[data-p-temp]"), o = $("[data-p-opis]"), e = $("[data-p-eur]");
      if (t && /\d/.test(t.textContent)) p.push("Beograd sada " + t.textContent.trim() + "C" + (o && o.textContent.trim() ? ", " + o.textContent.trim() : ""));
      if (e && /\d/.test(e.textContent)) p.push("evro " + e.textContent.trim() + " dinara (srednji kurs NBS)");
      return p.join("; ").slice(0, 300);
    }

    /* --- prikaz --- */
    function el(tag, cls, html) { var d = document.createElement(tag); if (cls) d.className = cls; if (html != null) d.innerHTML = html; return d; }
    function predlozi(t) {
      var m = String(t || "").match(/(?:^|\n)\s*PREDLOZI:\s*([^\n]*)/);
      return m ? m[1].split("|").map(function (x) { return x.replace(/[*\[\]]/g, "").trim(); }).filter(function (x) { return x.length > 2; }).slice(0, 3) : [];
    }
    function cist(t) { return String(t || "").replace(/\u2063/g, "").replace(/(?:^|\n)\s*PREDLOZI:[^\n]*/g, "").replace(/\n\s*PREDLOZI?:?\s*$/, "").trim(); }
    function webovi(t) {
      var out = [], s0 = {};
      String(t || "").replace(/\[w:(https:\/\/[^\s|\]]+)\|([^\]]*)\]/g, function (m, u, n) { if (!s0[u]) { s0[u] = 1; out.push({ u: u, n: n.trim() || u.replace(/^https:\/\/(www\.)?/, "").split("/")[0] }); } });
      return out;
    }
    function fmt(t, src) {
      var web = webovi(t);
      t = cist(t).replace(/\s*\[w:(https:\/\/[^\s|\]]+)\|[^\]]*\]/g, function (m, u) {
        for (var i = 0; i < web.length; i++) if (web[i].u === u) return "\u0001W" + i + "\u0001";
        return "";
      });
      var h = esc(nema(t)).replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s.,;:!?)]|$)/g, "$1<i>$2</i>");
      h = h.replace(/\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g, function (m, g) {
        return g.split(/\s*,\s*/).map(function (n) {
          var x = src[+n - 1]; if (!x) return "";
          return '<a class="pa-cite" href="' + esc(href(x.u)) + '" title="' + esc(x.t) + '">' + n + "</a>";
        }).join("");
      });
      h = h.replace(/\u0001W(\d+)\u0001/g, function (m, i) {
        var w = web[+i]; if (!w) return "";
        return '<a class="pa-cite pa-wc" href="' + esc(w.u) + '" target="_blank" rel="noopener nofollow" title="' + esc(w.n) + '">' + esc(w.u.replace(/^https:\/\/(www\.)?/, "").split("/")[0].slice(0, 22)) + "</a>";
      });
      // struktura: vodeća rečenica, oznake blokova, tačke i numerisani koraci; mešani redovi se grupišu
      var out = [], lista = null, prvi = true;
      function zatvori() { if (lista) { out.push(lista.tag === "ol" ? '<ol class="pa-ol">' + lista.li.join("") + "</ol>" : '<ul class="pa-ul">' + lista.li.join("") + "</ul>"); lista = null; } }
      h.split("\n").forEach(function (l) {
        var r = l.trim();
        if (!r) { zatvori(); return; }
        var mb = r.match(/^([-•])\s+(.*)$/), mn = r.match(/^(\d+)[.)]\s+(.*)$/);
        if (mb || mn) {
          var tag = mn ? "ol" : "ul";
          if (!lista || lista.tag !== tag) { zatvori(); lista = { tag: tag, li: [] }; }
          lista.li.push("<li>" + (mn ? mn[2] : mb[2]) + "</li>"); prvi = false; return;
        }
        zatvori();
        if (/^<b>[^<]{1,40}:<\/b>$/.test(r) || /^<b>[^<]{1,40}<\/b>:$/.test(r)) {
          var nz = r.replace(/<\/?b>/g, "").replace(/:$/, "");
          out.push('<p class="pa-sec' + (/^ukratko$/i.test(nz) ? " pa-sec-k" : "") + '">' + nz + "</p>"); prvi = false; return;
        }
        var mk = r.match(/^<b>(Ukratko):<\/b>\s*(.+)$/i);
        if (mk) { out.push('<p class="pa-kraj"><span>' + mk[1] + "</span>" + mk[2] + "</p>"); prvi = false; return; }
        out.push('<p' + (prvi ? ' class="pa-lead"' : "") + ">" + r + "</p>"); prvi = false;
      });
      zatvori();
      return out.join("");
    }
    function kartice(src, samo) {
      var lista = samo && samo.length ? samo.map(function (n) { return { n: n, x: src[n - 1] }; }) : src.map(function (x, i) { return { n: i + 1, x: x }; });
      lista = lista.filter(function (o) { return o.x; }).slice(0, 5);
      if (!lista.length) return null;
      var w = el("div", "pa-src");
      lista.forEach(function (o, k) {
        var a = el("a", "pa-card" + (k === 0 && o.x.i ? " pa-hero" : "")); a.href = href(o.x.u);
        var img = o.x.i ? '<span class="pa-img"><img src="' + esc(href(o.x.i)) + '" alt="" loading="lazy" decoding="async" onerror="this.parentNode.remove()"></span>' : "";
        a.innerHTML = img + '<span class="pa-ct"><span class="pa-meta"><span class="pa-n">' + o.n + "</span>" + esc(o.x.r || "") + (o.x.d ? " · " + esc(rel(o.x.d)) : "") + "</span><b>" + esc(o.x.t) + "</b>" + (k === 0 && o.x.l ? "<small>" + esc(o.x.l.slice(0, 160)) + (o.x.l.length > 160 ? "…" : "") + "</small>" : "") + "</span>";
        w.appendChild(a);
      });
      return w;
    }
    function citirani(t) {
      var s = {}, out = [];
      String(t).replace(/\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g, function (m, g) { g.split(/\s*,\s*/).forEach(function (n) { if (!s[n]) { s[n] = 1; out.push(+n); } }); });
      return out;
    }
    function scrollDno() { log.scrollTop = log.scrollHeight; }
    function uvod() {
      var w = el("div", "pa-intro");
      if (st.art) {
        w.innerHTML = '<p class="pa-hi">Pitajte o tekstu</p><p class="pa-about">' + esc(st.art.t) + "</p>";
      } else {
        w.innerHTML = '<p class="pa-hi">Dobar dan. Šta želite da saznate?</p><p>Odgovaram na osnovu tekstova Prestonice i uvek navodim izvore.</p>';
      }
      var c = el("div", "pa-chips");
      (st.art ? STARTERI_ART : STARTERI).forEach(function (q) { var b = el("button", "pa-chip"); b.type = "button"; b.textContent = q; b.addEventListener("click", function () { pitaj(q); }); c.appendChild(b); });
      w.appendChild(c);
      return w;
    }
    function bubble(m) {
      if (m.r === "u") { var u = el("div", "pa-m pa-u"); u.textContent = m.t; return u; }
      var a = el("div", "pa-m pa-a" + (m.fb ? " pa-fb" : ""));
      var body = el("div", "pa-txt"); a.appendChild(body);
      if (m.fb) {
        body.innerHTML = (m.t ? "<p>" + esc(m.t) + "</p>" : "") + (m.src && m.src.length ? '<p class="pa-fbh">Evo šta smo pisali o tome</p>' : "<p>Nismo pronašli naše tekstove o tome. Probajte drugačije pitanje ili pogledajte <a href=\"" + ROOT + "najnovije.html\">najnovije vesti</a>.</p>");
        var k = kartice(m.src || []); if (k) a.appendChild(k);
      } else {
        body.innerHTML = fmt(m.t, m.src || []);
        var kk = kartice(m.src || [], citirani(cist(m.t))); if (kk) { var h = el("p", "pa-srch", "Izvori"); a.appendChild(h); a.appendChild(kk); }
        var wb = webovi(m.t);
        if (wb.length) {
          var ww = el("div", "pa-web"); ww.appendChild(el("span", "pa-srch", "Sa interneta"));
          wb.slice(0, 5).forEach(function (w) { var l = el("a", "pa-wl"); l.href = w.u; l.target = "_blank"; l.rel = "noopener nofollow"; l.textContent = w.n; ww.appendChild(l); });
          a.appendChild(ww);
        }
        if (m.v) { var sp = el("button", "pa-say", '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z" fill="currentColor"/><path d="M16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>Poslušaj'); sp.type = "button"; sp.addEventListener("click", function () { Glas.izgovori(cist(m.t), true); }); a.appendChild(sp); }
      }
      return a;
    }
    function sledeca(m) {
      $$(".pa-next", log).forEach(function (x) { x.remove(); });
      var pr = m && !m.fb ? predlozi(m.t) : [];
      if (!pr.length) return;
      var c = el("div", "pa-chips pa-next");
      pr.forEach(function (q) { var b = el("button", "pa-chip"); b.type = "button"; b.textContent = q; b.addEventListener("click", function () { pitaj(q); }); c.appendChild(b); });
      log.appendChild(c);
    }
    function render() {
      log.innerHTML = "";
      log.appendChild(uvod());
      st.msgs.forEach(function (m) { log.appendChild(bubble(m)); });
      sledeca(st.msgs[st.msgs.length - 1]);
      scrollDno();
    }

    /* --- slanje --- */
    function istorija() {
      return st.msgs.filter(function (m) { return !m.fb && m.t; }).slice(-6).map(function (m) { return { uloga: m.r === "u" ? "korisnik" : "asistent", tekst: cist(m.t).replace(/\s*\[w:[^\]]*\]/g, "").slice(0, 1200) }; });
    }
    function mini(x) { return { t: x.t, u: x.u, d: x.d, r: secOf(x), i: x.i || "", l: (x.l || "").slice(0, 200) }; }
    function rezerva(q, src, poruka) {
      var m = { r: "a", fb: true, t: poruka || "", src: src.slice(0, 5).map(mini) };
      st.msgs.push(m); save(); return m;
    }
    var tekuciCtl = null;
    function pitaj(q, glasom, pokusaj) {
      q = (q || "").replace(/\s+/g, " ").trim().slice(0, 600);
      if (q && busy && glasom && (pokusaj || 0) < 8) { setTimeout(function () { pitaj(q, glasom, (pokusaj || 0) + 1); }, 150); return; }
      if (!q || busy) { if (glasom) Glas.gotovo(); return; }
      if (glasom) Glas.novo();
      $$(".pa-next", log).forEach(function (x) { x.remove(); });
      busy = true; box.classList.add("pa-busy");
      qi.value = ""; grow();
      var hist = istorija();
      st.msgs.push({ r: "u", t: q }); save();
      log.appendChild(bubble({ r: "u", t: q }));
      var a = el("div", "pa-m pa-a pa-wait"), body = el("div", "pa-txt", '<span class="pa-dots" aria-label="Asistent piše"><i></i><i></i><i></i></span>');
      a.appendChild(body); log.appendChild(a); scrollDno();
      var src = [];
      function zavrsi(m) { busy = false; box.classList.remove("pa-busy"); if (m) { var b = bubble(m); log.replaceChild(b, a); sledeca(m); } scrollDno(); }
      function pad(poruka) { zavrsi(rezerva(q, src, poruka)); if (glasom) Glas.gotovo(poruka || "Nisam uspeo da odgovorim. Evo naših tekstova o tome."); }
      loadIndex().then(function () {
        src = izaberi(q);
        var payload = { pitanje: q, istorija: hist, clanci: src.map(zaSlanje), stanje: stanje(), rezim: glasom ? "glas" : "tekst" };
        while (bajtova(payload) > 46000 && payload.clanci.length > 3) { payload.clanci.pop(); src = src.slice(0, payload.clanci.length); }
        while (bajtova(payload) > 46000 && payload.istorija.length) payload.istorija.shift();
        var ctl = window.AbortController ? new AbortController() : null, tm = setTimeout(function () { if (ctl) ctl.abort(); }, 30000); tekuciCtl = ctl;
        return fetch(API, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), signal: ctl ? ctl.signal : undefined }).then(function (r) {
          var ct = r.headers.get("Content-Type") || "";
          if (!r.ok || ct.indexOf("text/plain") < 0) {
            clearTimeout(tm);
            if (ct.indexOf("json") >= 0 && (r.status === 429 || r.status === 400 || r.status === 413)) return r.json().then(function (j) { pad(j && j.greska); }, function () { pad(); });
            pad(); return;
          }
          var m = { r: "a", t: "", src: src.map(mini), v: 1 }, done = false, izg = 0;
          function crtaj() {
            var trazi = m.t.indexOf("\u2063") >= 0 && !cist(m.t.split("\u2063").pop()).trim();
            a.classList.remove("pa-wait"); body.innerHTML = (trazi ? '<p class="pa-net"><span class="pa-dots"><i></i><i></i><i></i></span> Tražim najnovije podatke…</p>' : "") + fmt(m.t, m.src) + (done ? "" : '<span class="pa-caret" aria-hidden="true"></span>'); scrollDno();
            if (glasom) { var c = cist(m.t).replace(/\s*\[w:[^\]]*\]/g, "").replace(/\n\s*P(R(E(D(L(O(Z(I(:[^\n]*)?)?)?)?)?)?)?)?$/, ""), z = c.slice(izg); var kraj0 = -1, re = /[.!?…](?=\s)/g, x; while ((x = re.exec(z))) kraj0 = x.index + 1; if (kraj0 > 0 && (izg > 0 || kraj0 > 40)) { Glas.dodaj(z.slice(0, kraj0)); izg += kraj0; } }
          }
          function kraj() {
            clearTimeout(tm); done = true;
            m.t = nema(m.t).trim();
            if (!cist(m.t)) { pad(); return; }
            st.msgs.push(m); save(); zavrsi(m);
            if (glasom) { var cc = citirani(cist(m.t)); Pregled.auto(cc.length ? m.src[cc[0] - 1] : m.src[0]); }
            if (glasom) { var c = cist(m.t).replace(/\s*\[w:[^\]]*\]/g, ""); if (c.slice(izg).trim()) Glas.dodaj(c.slice(izg)); Glas.gotovo(); }
          }
          if (!r.body || !r.body.getReader || !window.TextDecoder) return r.text().then(function (t) { m.t = t; kraj(); });
          var rd = r.body.getReader(), dec = new TextDecoder();
          return (function korak() {
            return rd.read().then(function (x) {
              if (x.done) { m.t += dec.decode(); kraj(); return; }
              clearTimeout(tm); tm = setTimeout(function () { if (ctl) ctl.abort(); }, 30000);
              m.t += dec.decode(x.value, { stream: true }); crtaj(); return korak();
            });
          })().catch(function () { if (m.t.trim()) { m.t += " …"; kraj(); } else pad(); });
        });
      }).catch(function () { pad(); });
    }

    /* ======================= GLAS =======================
       Pravilo vlasnika: govori SAMO glas Prestonice (ElevenLabs preko /api/asistent/govor). Nema glasa pregledača.
       Slušanje: snimak (MediaRecorder) ide na /api/asistent/slusaj; u razgovoru uživo kraj rečenice prepoznaje se po tišini. */
    var Glas = (function () {
      var A = API.replace(/\/$/, ""), au = null, red = [], svira = false, uzivo = false, stanjeG = "", snima = null, tok = null, ctx = null, an = null, vadT = null, posle = null;
      var ui = $(".pa-uz", box), orb = ui && $(".pa-orb", ui), lbl = ui && $(".pa-ls", ui), trn = ui && $(".pa-lt", ui), micB = $("[data-pa-mic]", box);
      function podrzan() { return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder); }
      function postavi(x, txt) { stanjeG = x; if ((x === "govori" || x === "misli") && uzivo) setTimeout(cuvaj, 0); if (ui) { ui.setAttribute("data-s", x); if (lbl) lbl.textContent = txt || { slusa: "Slušam…", misli: "Razmišljam…", govori: "Govorim", stoji: "Dodirni da pričaš" }[x] || ""; } }
      function zvuk() { if (!au) { au = new Audio(); au.preload = "auto"; au.addEventListener("ended", function () { setTimeout(sledece, 90); }); au.addEventListener("error", function () { if (svira) sledece(); }); } return au; }
      var sled = null, utisan = false, mon = null, mic = null, micAn = null, micBuf = null;
      function adresa(t) { return A + "/govor?t=" + encodeURIComponent(pauze(izgovor(cir(t))).slice(0, 900)); }
      function unapred() { if (sled || !red.length || !window.fetch) return; var t = red[0], o = { t: t }; o.p = fetch(adresa(t), { credentials: "same-origin" }).then(function (r) { if (!r.ok) throw 0; return r.blob(); }).then(function (b) { return (o.u = URL.createObjectURL(b)); }).catch(function () { return null; }); sled = o; }
      function tisinaWav() { var n = 800, b = new ArrayBuffer(44 + n), v = new DataView(b), w = function (o, t) { for (var i = 0; i < t.length; i++) v.setUint8(o + i, t.charCodeAt(i)); }; w(0, "RIFF"); v.setUint32(4, 36 + n, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 8000, true); v.setUint32(28, 8000, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true); w(36, "data"); v.setUint32(40, n, true); for (var i = 0; i < n; i++) v.setUint8(44 + i, 128); return URL.createObjectURL(new Blob([b], { type: "audio/wav" })); }
      var TIHO = null;
      function otkljucaj() { var a = zvuk(); try { TIHO = TIHO || tisinaWav(); a.src = TIHO; var pr = a.play(); if (pr && pr.catch) pr.catch(function () {}); } catch (e) {} try { ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); if (ctx.state === "suspended") ctx.resume(); } catch (e) {} }
      function sledece() {
        if (!red.length) { svira = false; if (stanjeG === "govori" || stanjeG === "misli") { if (posle === "kraj") { posle = null; if (uzivo) slusajUzivo(); else postavi("stoji"); } } return; }
        svira = true; postavi("govori");
        var t = red.shift(), a = zvuk(), o = sled && sled.t === t ? sled : null; sled = null;
        function pusti(src) { if (!svira || utisan) return; a.src = src || adresa(t); var pr = a.play(); if (pr && pr.catch) pr.catch(function () { sledece(); }); unapred(); }
        if (o && o.u) pusti(o.u); else if (o) o.p.then(pusti); else pusti();
      }
      /* izgovor: ime sajta lepo izgovoreno; ćirilica je isprobana i isključena (CIR = false) */
      var CIR = false, LAT = { "Lj": "Љ", "LJ": "Љ", "lj": "љ", "Nj": "Њ", "NJ": "Њ", "nj": "њ", "Dž": "Џ", "DŽ": "Џ", "dž": "џ" }, SL = { a: "а", b: "б", c: "ц", "č": "ч", "ć": "ћ", d: "д", "đ": "ђ", e: "е", f: "ф", g: "г", h: "х", i: "и", j: "ј", k: "к", l: "л", m: "м", n: "н", o: "о", p: "п", r: "р", s: "с", "š": "ш", t: "т", u: "у", v: "в", z: "з", "ž": "ж", q: "кју", w: "в", x: "кс", y: "ј" };
      function cir(t) {
        t = String(t || "").replace(/https?:\/\/\S+/g, "").replace(/(?:www\.)?prestonica\.rs/gi, "Prestonica tačka er es").replace(/@prestonica\.?rs/gi, "Prestonica tačka er es");
        t = t.replace(/\b(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})\.?/g, "$1. $2. $3.");
        if (!CIR) return t; /* Daniel 6.12.2026: latinica zvuči bolje (snimak L) */
        return t.replace(/Lj|LJ|lj|Nj|NJ|nj|Dž|DŽ|dž|[A-Za-zČčĆćĐđŠšŽž]/g, function (c) {
          if (LAT[c]) return LAT[c]; var lo = c.toLowerCase(), r = SL[lo]; if (!r) return c;
          return c === lo ? r : r.charAt(0).toUpperCase() + r.slice(1);
        });
      }
      /* kratka pauza na kraju rečenice da se čuje kraj (ElevenLabs <break>), Daniel 6.12.2026 */
      /* izgovor imena koja glas kvari: samo za glas, tekst na ekranu ostaje isti. Dopuni kad Daniel javi novo ime. */
      var IZGOVOR = []; /* Daniel 6.12.2026: "Mihajlović" se čita kako jeste (snimak m1) */
      function izgovor(t) { IZGOVOR.forEach(function (p) { t = t.replace(p[0], p[1]); }); return t; }
      function pauze(t) { return String(t).replace(/([^\d\s][.!?…])\s+(?=["„“]?[A-ZČĆĐŠŽ])/g, '$1 <break time="0.35s" /> '); }
      function dodaj(t) { if (utisan) return; t = String(t || "").replace(/\[\d{1,2}(?:\s*,\s*\d{1,2})*\]/g, "").replace(/\*\*/g, "").replace(/\s+/g, " ").trim(); if (!t) return; red.push(t); if (!svira) sledece(); else unapred(); }
      function izgovori(t, rucno) { stani(true); utisan = false; if (rucno) otkljucaj(); var c = String(t || "").replace(/\s*\[w:[^\]]*\]/g, ""), dl = c.match(/[^.!?…]+[.!?…]*\s*/g) || [c], buf = ""; dl.forEach(function (x) { if ((buf + x).length > 380 && buf) { dodaj(buf); buf = ""; } buf += x; }); if (buf) dodaj(buf); posle = "kraj"; }
      function gotovo(poruka) { posle = "kraj"; if (poruka && uzivo) dodaj(poruka); if (!svira && !red.length) sledece(); }
      function stani(tiho) { red = []; svira = false; if (sled && sled.u) { try { URL.revokeObjectURL(sled.u); } catch (e) {} } sled = null; if (au) { try { au.pause(); au.removeAttribute("src"); au.load(); } catch (e) {} } if (!tiho) postavi("stoji"); }
      function zatvoriMic() { clearInterval(vadT); vadT = null; clearInterval(mon); mon = null; if (snima && snima.state !== "inactive") { try { snima.stop(); } catch (e) {} } if (mic) { mic.getTracks().forEach(function (t) { t.stop(); }); } mic = null; tok = null; micAn = null; }
      function otvoriMic() {
        if (mic && mic.active) return Promise.resolve(mic);
        return navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } }).then(function (s) {
          mic = s; tok = s;
          try { ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); if (ctx.state === "suspended") ctx.resume(); var izv = ctx.createMediaStreamSource(s); micAn = ctx.createAnalyser(); micAn.fftSize = 1024; izv.connect(micAn); micBuf = new Uint8Array(micAn.fftSize); } catch (e) { micAn = null; }
          return s;
        });
      }
      function nivo() { if (!micAn) return 0; micAn.getByteTimeDomainData(micBuf); var z = 0; for (var i = 0; i < micBuf.length; i++) { var v = (micBuf[i] - 128) / 128; z += v * v; } return Math.sqrt(z / micBuf.length); }
      /* PREKIDANJE (Daniel 8.12.2026): dok asistent govori ili razmišlja, mikrofon sluša; čim korisnik progovori (oko 0,2 s glasa
         jačeg od odjeka zvučnika), glas staje u istom trenutku, odgovor u toku se prekida i snimanje kreće odmah. */
      function cuvaj() {
        if (!uzivo || mon || !podrzan()) return;
        otvoriMic().then(function () {
          if (mon || !uzivo) return;
          var iznad = 0, pod = 0.02, t0 = Date.now();
          mon = setInterval(function () {
            if (!uzivo || (stanjeG !== "govori" && stanjeG !== "misli")) { clearInterval(mon); mon = null; return; }
            var r = nivo(), prag = Math.max(0.045, pod * 2.6);
            if (r < prag) pod = pod * 0.96 + r * 0.04;
            if (Date.now() - t0 > 250 && r > prag) iznad++; else iznad = Math.max(0, iznad - 1);
            if (iznad >= 4) { clearInterval(mon); mon = null; prekini(); }
          }, 45);
        }).catch(function () {});
      }
      function prekini() {
        utisan = true; stani(true); posle = null;
        if (tekuciCtl) { try { tekuciCtl.abort(); } catch (e) {} }
        if (trn) trn.textContent = "";
        slusajUzivo();
      }
      function tip() { var t = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]; for (var i = 0; i < t.length; i++) if (MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t[i])) return t[i]; return ""; }
      function prepisi(blob) {
        return fetch(A + "/slusaj", { method: "POST", headers: { "Content-Type": (blob.type || "audio/webm").split(";")[0] }, body: blob }).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error((j && j.greska) || "greška"); return (j && j.tekst) || ""; }); });
      }
      // snimanje; autoKraj = kraj na tišinu (razgovor uživo)
      function snimi(autoKraj, gotov) {
        otvoriMic().then(function (s) {
          var dijelovi = [], t = tip(), mr = new MediaRecorder(s, t ? { mimeType: t } : undefined), start = Date.now(), govorio = false, tisina = 0, glasno = 0, pod = 0.012;
          snima = mr;
          mr.ondataavailable = function (e) { if (e.data && e.data.size) dijelovi.push(e.data); };
          mr.onstop = function () { var b = new Blob(dijelovi, { type: mr.mimeType || t || "audio/webm" }); clearInterval(vadT); vadT = null; snima = null; if (!uzivo) zatvoriMic(); gotov(govorio || !autoKraj || mr._rucno ? b : null); };
          mr.start(200);
          if (!micAn) { if (autoKraj) setTimeout(function () { if (mr.state !== "inactive") mr.stop(); }, 7000); return; }
          vadT = setInterval(function () {
            var rms = nivo(), prag = Math.max(0.028, pod * 2.4);
            if (orb) orb.style.setProperty("--lvl", Math.min(1, rms * 9).toFixed(2));
            if (rms > prag) { glasno++; if (glasno >= 3) govorio = true; tisina = 0; } else { glasno = 0; tisina += 50; if (!govorio) pod = pod * 0.95 + rms * 0.05; }
            var dugo = Date.now() - start;
            if (autoKraj && ((govorio && tisina > 700) || (!govorio && dugo > 9000))) { clearInterval(vadT); vadT = null; mr.stop(); }
            if (dugo > 45000) { clearInterval(vadT); vadT = null; mr.stop(); }
          }, 50);
        }).catch(function () { postavi("stoji", "Dozvoli mikrofon u pregledaču"); if (micB) micB.classList.remove("on"); gotov(null, true); });
      }
      function slusajUzivo() {
        if (!uzivo) return;
        postavi("slusa"); if (trn) trn.textContent = "";
        snimi(true, function (b, odbijen) {
          if (!uzivo) return;
          if (odbijen) { uzivo = false; return; }
          if (!b) { postavi("stoji", "Dodirni da pričaš"); uzivo = false; ui && ui.classList.remove("na"); return; }
          postavi("misli");
          prepisi(b).then(function (q) {
            if (!uzivo) return;
            if (!q || q.length < 2) { slusajUzivo(); return; }
            if (trn) trn.textContent = "„" + q + "“";
            if (/^(stop|kraj|hvala,? to je sve|ćao|cao|doviđenja|dovidjenja)[.!]?$/i.test(q.trim())) { iskljuci(); return; }
            var kom = Pregled.komanda(q); if (kom) { postavi("slusa", kom); setTimeout(slusajUzivo, 700); return; }
            posle = null; pitaj(q, true);
          }).catch(function (e) { postavi("stoji", e.message || "Glas trenutno nije dostupan"); uzivo = false; });
        });
      }
      function ukljuci() {
        if (!podrzan()) { toast("Ovaj pregledač ne podržava razgovor glasom. Otkucajte pitanje."); return; }
        otkljucaj(); uzivo = true; if (ui) { ui.hidden = false; ui.classList.remove("mini"); ui.classList.add("na"); } box.classList.add("pa-voice");
        clearTimeout(miniT); miniT = setTimeout(function () { if (uzivo && ui) { ui.classList.add("mini"); box.classList.add("pa-mini"); } }, mqRed && mqRed.matches ? 0 : 2200);
        if (!pozdravljen) { pozdravljen = true; try { sessionStorage.setItem("pa_pozdrav", "1"); } catch (e) {} postavi("govori"); dodaj("Ćao, ovde Prestonica, prestonica.rs. Pitaj šta god te zanima, slušam."); gotovo(); }
        else slusajUzivo();
      }
      var miniT = null, pozdravljen = false; try { pozdravljen = sessionStorage.getItem("pa_pozdrav") === "1"; } catch (e) {}
      function uzVeliki(da) { if (!ui) return; var m = da === undefined ? !ui.classList.contains("mini") : !da; ui.classList.toggle("mini", m); box.classList.toggle("pa-mini", m); }
      function iskljuci() { clearTimeout(miniT); uzivo = false; posle = null; zatvoriMic(); stani(true); postavi("stoji"); if (ui) { ui.classList.remove("na", "mini"); ui.hidden = true; } box.classList.remove("pa-voice", "pa-mini"); }
      // glasovna poruka: dodir počinje snimanje, drugi dodir šalje
      function poruka() {
        if (!podrzan()) { toast("Ovaj pregledač ne podržava snimanje. Otkucajte pitanje."); return; }
        if (snima) { snima.stop(); return; }
        otkljucaj(); micB.classList.add("on"); qi.placeholder = "Snimam… dodirni ponovo da pošalješ";
        snimi(false, function (b) {
          micB.classList.remove("on"); qi.placeholder = "Pitajte bilo šta o vestima...";
          if (!b) return;
          qi.placeholder = "Prepisujem…";
          prepisi(b).then(function (q) { qi.placeholder = "Pitajte bilo šta o vestima..."; if (q) pitaj(q); }).catch(function (e) { qi.placeholder = "Pitajte bilo šta o vestima..."; toast(e.message || "Nisam razumeo snimak"); });
        });
      }
      if (micB) micB.addEventListener("click", poruka);
      $$("[data-pa-live]", box).forEach(function (b) { b.addEventListener("click", function () { uzivo ? iskljuci() : ukljuci(); }); });
      if (orb) orb.addEventListener("click", function () { if (stanjeG === "govori") { stani(true); posle = null; slusajUzivo(); } else if (stanjeG === "slusa" && snima) { snima._rucno = true; snima.stop(); } else if (stanjeG === "stoji") { uzivo = true; slusajUzivo(); } });
      $$("[data-pa-live-x]", box).forEach(function (b) { b.addEventListener("click", iskljuci); });
      $$("[data-pa-uzbig]", box).forEach(function (b) { b.addEventListener("click", function () { clearTimeout(miniT); uzVeliki(); }); });
      return { novo: function () { utisan = false; }, dodaj: dodaj, gotovo: gotovo, izgovori: izgovori, iskljuci: iskljuci, stani: stani, uzivo: function () { return uzivo; }, uzVeliki: uzVeliki };
    })();

    /* ======================= PREGLED u asistentu =======================
       Daniel 6.12.2026: sve iz asistenta otvara se u njemu (tekst, video), može da se uveća ili otvori u novom prozoru.
       Glasovne komande: uvećaj, smanji, pusti video, otvori prvi/drugi/treći, zatvori pregled, pauza. */
    var Pregled = (function () {
      var stg = $(".pa-stage", box), sb = stg && $(".pa-sbody", stg), stl = stg && $(".pa-st", stg), sout = stg && $("[data-pa-sout]", stg), cur = null, keš = {};
      function ytId(x) { var m = String((x && x.i) || "").match(/\/vi\/([\w-]{11})\//); return m ? m[1] : ""; }
      function jeVideo(x) { return x && (/^video\//.test(x.u) || /\/video\//.test(x.u) || !!ytId(x)); }
      function zatvori() { if (!stg) return; cur = null; stg.hidden = true; box.classList.remove("pa-prev"); if (sb) sb.innerHTML = ""; }
      function video(x, id, play) {
        sb.innerHTML = '<div class="pa-vid"><iframe src="https://www.youtube-nocookie.com/embed/' + esc(id) + "?rel=0&playsinline=1&modestbranding=1" + (play ? "&autoplay=1" : "") + '" title="' + esc(x.t) + '" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen loading="lazy"></iframe></div><div class="pa-rd"><h3>' + esc(x.t) + "</h3>" + (x.l && x.l !== x.t ? "<p>" + esc(x.l.slice(0, 280)) + "</p>" : "") + '<a class="pa-full" href="' + esc(href(x.u)) + '">Otvori stranicu snimka</a></div>';
        if (sout) sout.href = "https://www.youtube.com/watch?v=" + id;
      }
      function citaj(x) {
        sb.innerHTML = '<div class="pa-rd pa-ld">' + (x.i ? '<img class="pa-rimg" src="' + esc(href(x.i)) + '" alt="">' : "") + "<h3>" + esc(x.t) + '</h3><span class="pa-dots"><i></i><i></i><i></i></span></div>';
        var u = href(x.u);
        (keš[u] ? Promise.resolve(keš[u]) : fetch(u).then(function (r) { if (!r.ok) throw 0; return r.text(); }).then(function (h) { keš[u] = h; return h; })).then(function (h) {
          if (cur !== x) return;
          var d = new DOMParser().parseFromString(h, "text/html");
          var yt = d.querySelector("[data-yt]"); if (yt) { video(x, yt.getAttribute("data-yt"), false); return; }
          var h1 = d.querySelector(".art-head h1, h1"), ld = d.querySelector(".art-lead"), og = d.querySelector('meta[property="og:image"]');
          var img = (x.i && href(x.i)) || (og && og.content) || "";
          var tela = [].slice.call(d.querySelectorAll(".art-body > p, .art-body > h2, .art-body > .art-h, .art-body > ul, .art-body > blockquote")).slice(0, 40);
          var w = el("div", "pa-rd");
          w.innerHTML = (img ? '<img class="pa-rimg" src="' + esc(img) + '" alt="" onerror="this.remove()">' : "") + '<p class="pa-rmeta">' + esc([x.r, x.d ? rel(x.d) : ""].filter(Boolean).join(" · ")) + "</p><h3>" + esc(h1 ? h1.textContent.trim() : x.t) + "</h3>" + (ld ? '<p class="pa-rlead">' + esc(ld.textContent.trim()) + "</p>" : "");
          tela.forEach(function (n) { var c = el(/^(H2|H3)$/.test(n.tagName) || n.classList.contains("art-h") ? "h4" : n.tagName === "UL" ? "ul" : n.tagName === "BLOCKQUOTE" ? "blockquote" : "p"); if (c.tagName === "UL") [].slice.call(n.querySelectorAll("li")).forEach(function (li) { var l = el("li"); l.textContent = li.textContent.trim(); c.appendChild(l); }); else c.textContent = n.textContent.replace(/\s+/g, " ").trim(); if (c.textContent) w.appendChild(c); });
          if (!tela.length && x.l) w.appendChild(el("p", "", esc(x.l)));
          var ft = el("div", "pa-rft"); var a1 = el("a", "pa-full", "Ceo tekst na portalu"); a1.href = u; var b1 = el("button", "pa-chip", "Pitaj o ovom tekstu"); b1.type = "button";
          b1.addEventListener("click", function () { st.art = { u: x.u, t: x.t, l: x.l || "", d: x.d || "", k: "vest", src: [], _full: tela.map(function (n) { return n.textContent; }).join(" ").slice(0, 1500), _sec: x.r || "" }; st.msgs = []; save(); zatvori(); render(); qi.focus(); });
          ft.appendChild(a1); ft.appendChild(b1); w.appendChild(ft);
          sb.innerHTML = ""; sb.appendChild(w); sb.scrollTop = 0;
        }).catch(function () { if (cur === x) sb.innerHTML = '<div class="pa-rd"><h3>' + esc(x.t) + '</h3><p>Pregled nije uspeo. <a class="pa-full" href="' + esc(u) + '">Otvori tekst</a></p></div>'; });
      }
      function otvori(x, play) {
        if (!stg || !x) return false; cur = x; stg.hidden = false; box.classList.add("pa-prev");
        if (stl) stl.textContent = jeVideo(x) ? "Video" : (x.r || "Tekst"); if (sout) sout.href = href(x.u);
        var id = ytId(x); if (id) video(x, id, !!play); else citaj(x);
        if (!(mqRed && mqRed.matches)) { stg.classList.remove("pa-sin"); void stg.offsetWidth; stg.classList.add("pa-sin"); }
        return true;
      }
      function izvori() { for (var i = st.msgs.length - 1; i >= 0; i--) if (st.msgs[i].r === "a" && st.msgs[i].src && st.msgs[i].src.length) { var m = st.msgs[i], c = m.fb ? [] : citirani(cist(m.t)); return c.length ? c.map(function (n) { return m.src[n - 1]; }).filter(Boolean).concat(m.src.filter(function (x, k) { return c.indexOf(k + 1) < 0; })) : m.src; } return []; }
      function velik(da) { var b = da === undefined ? !box.classList.contains("pa-big") : da; box.classList.toggle("pa-big", b); $$("[data-pa-big]", box).forEach(function (x) { x.setAttribute("aria-label", b ? "Smanji asistenta" : "Uvećaj asistenta"); x.title = b ? "Smanji" : "Uvećaj"; }); }
      var RB = { prvi: 1, prva: 1, prvo: 1, jedan: 1, drugi: 2, druga: 2, drugo: 2, dva: 2, treci: 3, treca: 3, trece: 3, tri: 3, cetvrti: 4, cetvrta: 4, peti: 5, peta: 5 };
      function komanda(q) {
        var f = fold(q).replace(/[.,!?]/g, " ").replace(/\s+/g, " ").trim(); if (f.split(" ").length > 7) return "";
        if (/^(zatvori|skloni|sakrij)( (pregled|video|snimak|tekst|to))?$|^nazad$/.test(f)) { zatvori(); return "Zatvoreno. Slušam…"; }
        if (/^(pauza|pauziraj|stani video|zaustavi( video| snimak)?)$/.test(f)) { if (cur) otvori(cur, false); return "Pauzirano. Slušam…"; }
        if (/(uvecaj|povecaj|ceo ekran|preko celog|vece)/.test(f) && !/(cen|plat|porez)/.test(f)) { velik(true); return "Uvećano. Slušam…"; }
        if (/^(smanji|umanji|manje|vrati (na )?malo)/.test(f)) { velik(false); return "Smanjeno. Slušam…"; }
        var L = izvori(); if (!L.length) return "";
        if (/^(pusti|pokreni|prikazi|daj)( mi)?( (taj|ovaj|prvi))? ?(video|snimak|klip)?$/.test(f) && /(pusti|pokreni|video|snimak|klip)/.test(f)) { var v = L.filter(jeVideo)[0]; if (v) { otvori(v, true); Glas.stani(true); return "Puštam snimak."; } return ""; }
        var m = f.match(/^(otvori|prikazi|pokazi|procitaj)( mi)? (\S+)( (tekst|clanak|vest|izvor|snimak|video))?$/); if (m && (RB[m[3]] || /^(tekst|clanak|vest|izvor|to|ga)$/.test(m[3]))) { var x = L[(RB[m[3]] || 1) - 1]; if (x) { otvori(x, false); return "Otvoreno. Slušam…"; } }
        return "";
      }
      if (stg) $("[data-pa-sx]", stg).addEventListener("click", zatvori);
      $$("[data-pa-big]", box).forEach(function (b) { b.addEventListener("click", function () { velik(); }); });
      /* klik na izvor otvara pregled ovde; Ctrl ili Cmd klik otvara novi prozor kao i ranije */
      log.addEventListener("click", function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
        var a = e.target.closest && e.target.closest("a.pa-card, a.pa-cite:not(.pa-wc)"); if (!a) return;
        var h = a.getAttribute("href") || "", x = null;
        for (var i = st.msgs.length - 1; i >= 0 && !x; i--) (st.msgs[i].src || []).forEach(function (s0) { if (!x && href(s0.u) === h) x = s0; });
        if (!x) { var t0 = a.querySelector("b"); x = { u: h.replace(ROOT, ""), t: (t0 ? t0.textContent : a.title) || "Tekst", i: "", r: "" }; }
        e.preventDefault(); otvori(x, false);
      });
      document.addEventListener("keydown", function (e) { if (e.key === "Escape" && stg && !stg.hidden) { e.stopImmediatePropagation(); zatvori(); } }, true);
      return { otvori: otvori, zatvori: zatvori, komanda: komanda, velik: velik, auto: function (x) { if (x && Glas.uzivo()) otvori(x, false); } };
    })();

    /* --- otvaranje i zatvaranje --- */
    function phone() { return !!(mqPhone && mqPhone.matches); }
    function open(focus) {
      if (!opened) { load(); render(); opened = true; }
      clearTimeout(hideT);
      panel.hidden = false; if (phone()) { scrim.hidden = false; document.documentElement.classList.add("pa-lock"); }
      void panel.offsetWidth;
      box.classList.add("pa-on"); fab.setAttribute("aria-expanded", "true");
      loadIndex();
      if (focus !== false && !(window.matchMedia && matchMedia("(pointer: coarse)").matches)) setTimeout(function () { qi.focus(); }, 60);
    }
    function close() {
      Glas.iskljuci(); Pregled.zatvori(); Pregled.velik(false); box.classList.remove("pa-low");
      box.classList.remove("pa-on", "pa-kbon"); box.style.setProperty("--pa-kb", "0px"); fab.setAttribute("aria-expanded", "false");
      document.documentElement.classList.remove("pa-lock");
      var t = mqRed && mqRed.matches ? 0 : 320;
      hideT = setTimeout(function () { panel.hidden = true; scrim.hidden = true; }, t);
      if (document.activeElement && panel.contains(document.activeElement)) fab.focus();
    }
    fab.addEventListener("click", function () { box.classList.contains("pa-on") ? close() : open(); });
    $$("[data-pa-close]", box).forEach(function (b) { b.addEventListener("click", close); });
    $("[data-pa-new]", box).addEventListener("click", function () { st.msgs = []; st.art = null; save(); render(); qi.focus(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && box.classList.contains("pa-on")) close(); });
    form.addEventListener("submit", function (e) { e.preventDefault(); pitaj(qi.value); });
    function grow() { qi.style.height = "auto"; qi.style.height = Math.min(qi.scrollHeight, 132) + "px"; }
    qi.addEventListener("input", grow);
    qi.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); pitaj(qi.value); } });

    /* prevlačenje za vrh: gore = veće, dole = manje, skroz dole = skloni (Daniel 6.12.2026) */
    (function () {
      var hd = $(".pa-head", box), gb = $(".pa-grab", box); if (!hd || !window.PointerEvent) return;
      var y0 = 0, h0 = 0, dy = 0, vuce = false, pid = null, t0 = 0;
      function nivo() { return box.classList.contains("pa-big") ? 2 : box.classList.contains("pa-low") ? 0 : 1; }
      function postavi(n) { box.classList.toggle("pa-low", n === 0); Pregled.velik(n === 2); }
      var el0 = hd;
      function dole(e) {
        if (e.button || (e.target.closest && e.target.closest("button,a"))) return;
        el0 = e.currentTarget; vuce = true; pid = e.pointerId; y0 = e.clientY; dy = 0; t0 = Date.now(); h0 = panel.getBoundingClientRect().height;
        try { el0.setPointerCapture(pid); } catch (x) {} box.classList.add("pa-drag");
      }
      hd.addEventListener("pointerdown", dole); if (gb) gb.addEventListener("pointerdown", dole);
      function vuci(e) {
        if (!vuce || e.pointerId !== pid) return; dy = e.clientY - y0;
        var vis = window.visualViewport ? visualViewport.height : window.innerHeight;
        var h = Math.max(140, Math.min(vis, h0 - dy));
        panel.style.height = h + "px"; panel.style.maxHeight = "none"; panel.style.minHeight = "0";
        panel.style.opacity = dy > 120 ? String(Math.max(.35, 1 - (dy - 120) / 260)) : "";
      }
      hd.addEventListener("pointermove", vuci); if (gb) gb.addEventListener("pointermove", vuci);
      function pusti(e) {
        if (!vuce || (e && e.pointerId !== pid)) return; vuce = false; box.classList.remove("pa-drag");
        try { el0.releasePointerCapture(pid); } catch (x) {}
        panel.style.height = panel.style.maxHeight = panel.style.minHeight = panel.style.opacity = "";
        var brzo = Math.abs(dy) / Math.max(1, Date.now() - t0) > .6, n = nivo();
        if (Math.abs(dy) < 30 && !brzo) return;
        if (dy > 0) { if (n === 0 || dy > h0 * .6 || (brzo && dy > 80 && n === 1 && dy > h0 * .45)) close(); else postavi(n - 1); }
        else postavi(Math.min(2, n + 1 + (-dy > window.innerHeight * .45 && n === 0 ? 1 : 0)));
      }
      hd.addEventListener("pointerup", pusti); hd.addEventListener("pointercancel", pusti); if (gb) { gb.addEventListener("pointerup", pusti); gb.addEventListener("pointercancel", pusti); }
    })();

    /* "Pitaj Prestonicu o ovom tekstu" */
    $$("[data-pa-art]").forEach(function (b) {
      b.addEventListener("click", function () {
        var u = b.getAttribute("data-pa-art"), h = $(".art-head h1"), l = $(".art-lead"), sec = $('meta[property="article:section"]'), pub = $('meta[property="article:published_time"]');
        var full = $$(".art-body > p, .art-body > .art-h").map(function (p) { return p.textContent.replace(/\s+/g, " ").trim(); }).join(" ").slice(0, 1500);
        var izv = $$(".srcbox li b").map(function (x) { return x.textContent.trim(); }).filter(function (v, i, a) { return a.indexOf(v) === i; }).slice(0, 5);
        var art = { u: u, t: h ? h.textContent.trim() : document.title, l: l ? l.textContent.trim() : "", d: pub ? pub.content : "", s: "", k: "vest", src: izv, _full: full, _sec: sec ? sec.content : "" };
        if (!opened) { load(); opened = true; }
        if (!st.art || st.art.u !== u) { st.msgs = []; }
        st.art = art; save(); render(); open();
      });
    });

    /* ne preklapa traku o kolačićima ni druge donje elemente */
    function podigni() {
      var lift = 0, k = document.getElementById("kolacici");
      if (k && k.getClientRects().length) {
        var r = k.getBoundingClientRect(), f = fab.getBoundingClientRect();
        if (r.right > f.left - 8 && r.left < f.right + 8) lift = Math.max(0, window.innerHeight - r.top + 10 - (window.innerHeight - f.bottom - (parseFloat(box.style.getPropertyValue("--pa-lift")) || 0)));
      }
      box.style.setProperty("--pa-lift", lift + "px");
    }
    if (window.MutationObserver) new MutationObserver(podigni).observe(document.body, { childList: true });
    addEventListener("resize", podigni); setTimeout(podigni, 1500);
    /* tastatura na telefonu: list ostaje iznad nje */
    /* iPhone: tastatura ne smanjuje stranicu nego samo vidljivi deo (visualViewport). List se zato postavlja
       tačno u vidljivi deo iznad tastature: dno na ivicu tastature, visina najviše koliko se vidi, vrh nikad
       ispod sata i Dynamic Islanda. Bez ovoga je gornja polovina lista ostajala odsečena (Daniel 6.12.2026). */
    var probe = document.createElement("div"); probe.style.cssText = "position:fixed;top:0;left:0;width:0;height:0;visibility:hidden;pointer-events:none;padding-top:env(safe-area-inset-top,0px)";
    document.body.appendChild(probe);
    var raf = 0;
    function mera() {
      raf = 0; var vv = window.visualViewport, L = document.documentElement.clientHeight || window.innerHeight;
      var safe = parseFloat(getComputedStyle(probe).paddingTop) || 0;
      var vh = vv ? vv.height : window.innerHeight, ot = vv ? vv.offsetTop : 0;
      var kbH = Math.max(0, Math.round(L - vh - ot)), on = kbH > 80 && phone() && box.classList.contains("pa-on");
      box.style.setProperty("--pa-kb", (on ? kbH : 0) + "px");
      box.style.setProperty("--pa-vh", Math.round(on ? vh : L) + "px");
      box.style.setProperty("--pa-top", Math.max(0, Math.round(safe - (on ? ot : 0))) + "px");
      box.classList.toggle("pa-kbon", on);
      if (on) { var lg = $("#pa-log", box); if (lg && document.activeElement === qi) lg.scrollTop = lg.scrollHeight; }
    }
    function kb() { if (!raf) raf = requestAnimationFrame(mera); }
    if (window.visualViewport) { visualViewport.addEventListener("resize", kb); visualViewport.addEventListener("scroll", kb); }
    addEventListener("resize", kb); addEventListener("orientationchange", function () { setTimeout(kb, 300); });
    qi.addEventListener("focus", function () { kb(); setTimeout(kb, 120); setTimeout(kb, 420); });
    qi.addEventListener("blur", function () { setTimeout(kb, 60); setTimeout(kb, 400); });
    fab.addEventListener("click", function () { setTimeout(kb, 30); });
    mera();
  })();
})();

/* ---------- X objave: ugrađuju se jedna po jedna, tek kad su blizu ekrana ---------- */
(function () {
  var els = [].slice.call(document.querySelectorAll("blockquote.x-embed"));
  if (!els.length) return;
  var t = document.documentElement.getAttribute("data-theme");
  var dark = t ? t === "dark" : !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  var queue = [], busy = false, ready = null;
  function api() {
    if (ready) return ready;
    ready = new Promise(function (res, rej) {
      if (window.twttr && window.twttr.widgets) return res(window.twttr);
      var s = document.createElement("script");
      s.src = "https://platform.twitter.com/widgets.js"; s.async = true; s.charset = "utf-8";
      s.onload = function () { var n = 0; (function w() { if (window.twttr && window.twttr.widgets) res(window.twttr); else if (n++ < 50) setTimeout(w, 100); else rej(); })(); };
      s.onerror = rej;
      document.body.appendChild(s);
    });
    return ready;
  }
  function next() {
    if (busy || !queue.length) return;
    busy = true;
    var el = queue.shift();
    api().then(function (tw) {
      el.classList.add("twitter-tweet"); el.setAttribute("data-theme", dark ? "dark" : "light");
      var done = false, fin = function () { if (!done) { done = true; busy = false; setTimeout(next, 150); } };
      tw.widgets.load(el.parentNode).then(fin, fin); setTimeout(fin, 6000);
    }, function () { busy = false; queue = []; });
  }
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { io.unobserve(e.target); queue.push(e.target); } });
      next();
    }, { rootMargin: "400px 0px" });
    els.forEach(function (el) { io.observe(el); });
  } else { queue = els.slice(0, 6); next(); }
})();


/* ---------- ankete čitalaca: glas jednim dodirom, rezultati tek posle glasa ---------- */
(function () {
  var els = Array.prototype.slice.call(document.querySelectorAll("[data-anketa]"));
  if (!els.length || !window.fetch) return;
  function ls(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } return null; }
  function glasova(n) { var d = n % 10, s = n % 100; return n + (d === 1 && s !== 11 ? " glas" : d >= 2 && d <= 4 && (s < 12 || s > 14) ? " glasa" : " glasova"); }
  function show(el, counts, mine) {
    var bs = el.querySelectorAll(".poll-b"), tot = 0, i;
    for (i = 0; i < bs.length; i++) tot += +(counts[i] || 0);
    el.classList.remove("busy"); el.classList.add("done");
    for (i = 0; i < bs.length; i++) {
      var n = +(counts[i] || 0), pc = tot ? Math.round(100 * n / tot) : 0, b = bs[i];
      b.disabled = true; b.style.setProperty("--p", pc + "%");
      b.querySelector(".poll-pct").textContent = pc + "%";
      b.classList.toggle("mine", mine !== null && String(i) === String(mine));
      b.setAttribute("aria-label", b.querySelector(".poll-t").textContent + ", " + pc + " odsto");
    }
    var nn = el.querySelector(".poll-n");
    if (nn) nn.textContent = glasova(tot) + (el.getAttribute("data-open") === "1" ? " · glasanje traje" : " · konačni rezultat");
  }
  function load(el) {
    var id = el.getAttribute("data-anketa");
    fetch(el.getAttribute("data-api") + "/rezultati?ids=" + encodeURIComponent(id))
      .then(function (r) { return r.json(); })
      .then(function (d) { show(el, (d.rezultati || {})[id] || {}, ls("pa:" + id)); })
      .catch(function () {});
  }
  els.forEach(function (el) {
    var id = el.getAttribute("data-anketa"), open = el.getAttribute("data-open") === "1";
    if (!open || ls("pa:" + id) !== null) { load(el); return; }
    Array.prototype.slice.call(el.querySelectorAll(".poll-b")).forEach(function (b) {
      b.addEventListener("click", function () {
        if (el.classList.contains("busy") || el.classList.contains("done")) return;
        el.classList.add("busy");
        var o = b.getAttribute("data-o");
        fetch(el.getAttribute("data-api") + "/glas", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: id, o: +o }) })
          .then(function (r) { if (!r.ok && r.status !== 409) throw new Error(r.status); return r.json(); })
          .then(function (d) { ls("pa:" + id, d.tvoj !== undefined ? String(d.tvoj) : o); show(el, d.rezultati || {}, d.tvoj !== undefined ? d.tvoj : o); })
          .catch(function () { el.classList.remove("busy"); var nn = el.querySelector(".poll-n"); if (nn) nn.textContent = "Glas nije zabeležen, pokušajte ponovo"; });
      });
    });
  });
})();

/* ---------- sirok ekran: desno polje uzivo (sat, vreme, kursna lista) ---------- */
(function () {
  var box = document.querySelector("[data-live]");
  if (!box || !window.matchMedia) return;
  var mq = window.matchMedia("(min-width: 1680px)"), started = false;
  var DAN = ["nedelja", "ponedeljak", "utorak", "sreda", "četvrtak", "petak", "subota"], DK = ["Ned", "Pon", "Uto", "Sre", "Čet", "Pet", "Sub"];
  var MES = ["januar", "februar", "mart", "april", "maj", "jun", "jul", "avgust", "septembar", "oktobar", "novembar", "decembar"];
  var WMO = {0: "Vedro", 1: "Pretežno vedro", 2: "Delimično oblačno", 3: "Oblačno", 45: "Magla", 48: "Magla", 51: "Rosulja", 53: "Rosulja", 55: "Rosulja", 61: "Slaba kiša", 63: "Kiša", 65: "Jaka kiša", 66: "Ledena kiša", 67: "Ledena kiša", 71: "Slab sneg", 73: "Sneg", 75: "Jak sneg", 77: "Sneg", 80: "Pljuskovi", 81: "Pljuskovi", 82: "Jaki pljuskovi", 85: "Snežni pljuskovi", 86: "Snežni pljuskovi", 95: "Grmljavina", 96: "Grmljavina", 99: "Grmljavina"};
  var S = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
  var SUN = '<circle cx="12" cy="12" r="4.2" ' + S + '/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6" ' + S + '/>';
  var CLOUD = '<path d="M7 18h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7.1 9.6 4.2 4.2 0 0 0 7 18z" ' + S + '/>';
  var ICO = {
    sun: SUN,
    part: '<circle cx="8.5" cy="8.5" r="3.2" ' + S + '/><path d="M8.5 2.5v1.4M2.5 8.5h1.4M4.3 4.3l1 1M12.7 4.3l-1 1" ' + S + '/><path d="M9 19h8.5a3.4 3.4 0 0 0 .5-6.76 4.7 4.7 0 0 0-8.9-1.2A3.6 3.6 0 0 0 9 19z" ' + S + '/>',
    cloud: CLOUD,
    fog: '<path d="M4 9h16M6 13h12M4 17h16" ' + S + '/>',
    rain: CLOUD + '<path d="M9 20.5l-.8 1.6M13 20.5l-.8 1.6M17 20.5l-.8 1.6" ' + S + '/>',
    snow: CLOUD + '<path d="M9 21h.01M13 21h.01M17 21h.01" ' + S + ' stroke-width="3"/>',
    storm: CLOUD + '<path d="M12.5 17.5l-2 3h3l-2 3" ' + S + '/>'
  };
  function ico(c) {
    var k = c === 0 ? "sun" : c <= 2 ? "part" : c === 3 ? "cloud" : c <= 48 ? "fog" : c <= 67 || (c >= 80 && c <= 82) ? "rain" : c <= 86 ? "snow" : "storm";
    return '<svg viewBox="0 0 24 24" aria-hidden="true">' + ICO[k] + "</svg>";
  }
  function bg() { return new Date(new Date().toLocaleString("en-US", { timeZone: "Europe/Belgrade" })); }
  function sat() {
    var d = bg(), t = box.querySelector("[data-g-time]"), dt = box.querySelector("[data-g-date]");
    if (t) t.textContent = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    if (dt) dt.textContent = DAN[d.getDay()] + ", " + d.getDate() + ". " + MES[d.getMonth()];
  }
  function metKod(s) {
    s = (s || "").split("_")[0];
    if (/thunder/.test(s)) return 95; if (/snow/.test(s)) return 73; if (/sleet/.test(s)) return 66; if (/showers/.test(s)) return 80;
    if (/heavyrain/.test(s)) return 65; if (/lightrain/.test(s)) return 61; if (/rain/.test(s)) return 63; if (/fog/.test(s)) return 45;
    if (s === "partlycloudy") return 2; if (s === "fair") return 1; if (s === "clearsky") return 0; return 3;
  }
  function crtaj(temp, kod, feel, dani) {
    box.querySelector("[data-g-temp]").textContent = Math.round(temp) + "°";
    box.querySelector("[data-g-opis]").textContent = WMO[kod] || "";
    box.querySelector("[data-g-ico]").innerHTML = ico(kod);
    box.querySelector("[data-g-feel]").textContent = feel;
    box.querySelector("[data-g-days]").innerHTML = dani.slice(0, 3).map(function (x) {
      return "<li>" + DK[x.d.getDay()] + ico(x.kod) + "<b>" + Math.round(x.max) + "° <span>" + Math.round(x.min) + "°</span></b></li>";
    }).join("");
  }
  function vremeMet() {
    fetch("https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=44.82&lon=20.46").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.properties) return;
      var ts = j.properties.timeseries, c = ts[0].data, det = c.instant.details;
      var sym = ((c.next_1_hours || c.next_6_hours || {}).summary || {}).symbol_code;
      var danas = new Date().toLocaleDateString("en-CA", { timeZone: "Europe/Belgrade" }), po = {}, red = [];
      ts.forEach(function (x) {
        var dt = new Date(x.time), k = dt.toLocaleDateString("en-CA", { timeZone: "Europe/Belgrade" });
        if (k === danas) return;
        var h = +dt.toLocaleString("en-US", { timeZone: "Europe/Belgrade", hour: "2-digit", hour12: false }) % 24, t = x.data.instant.details.air_temperature;
        if (!po[k]) { po[k] = { d: new Date(k + "T12:00:00"), max: t, min: t, kod: 3, h: 99 }; red.push(po[k]); }
        var p = po[k]; p.max = Math.max(p.max, t); p.min = Math.min(p.min, t);
        var s6 = ((x.data.next_6_hours || x.data.next_1_hours || {}).summary || {}).symbol_code;
        if (s6 && Math.abs(h - 12) < Math.abs(p.h - 12)) { p.h = h; p.kod = metKod(s6); }
      });
      crtaj(det.air_temperature, metKod(sym), "vlažnost " + Math.round(det.relative_humidity) + "% · vetar " + Math.round(det.wind_speed * 3.6) + " km/h", red);
    }).catch(function () {});
  }
  function vreme() {
    fetch("https://api.open-meteo.com/v1/forecast?latitude=44.82&longitude=20.46&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min&timezone=Europe%2FBelgrade&forecast_days=4")
      .then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        if (!j || !j.current) return vremeMet();
        var c = j.current, d = j.daily, dani = [];
        for (var i = 1; i < 4 && d && d.time && i < d.time.length; i++) dani.push({ d: new Date(d.time[i] + "T12:00:00"), kod: d.weather_code[i], max: d.temperature_2m_max[i], min: d.temperature_2m_min[i] });
        crtaj(c.temperature_2m, c.weather_code, "oseća se " + Math.round(c.apparent_temperature) + "° · vetar " + Math.round(c.wind_speed_10m) + " km/h", dani);
      }).catch(vremeMet);
  }
  function kurs() {
    fetch("https://kurs.resenje.org/api/v1/rates/today").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.rates) return;
      var want = ["EUR", "USD", "CHF", "GBP", "BAM"], by = {};
      j.rates.forEach(function (x) { by[x.code] = x; });
      var html = "";
      want.forEach(function (c) {
        var x = by[c]; if (!x) return;
        var v = x.exchange_middle / (x.parity || 1);
        html += "<li><span>1 " + c + "</span><i></i><b>" + v.toFixed(2).replace(".", ",") + " <small>din</small></b></li>";
      });
      if (html) box.querySelector("[data-g-fx]").innerHTML = html;
    }).catch(function () {});
  }
  function start() {
    if (started || !mq.matches) return;
    started = true;
    sat(); vreme(); kurs();
    setInterval(sat, 20000);
    setInterval(function () { if (!document.hidden) vreme(); }, 20 * 60000);
    setInterval(function () { if (!document.hidden) kurs(); }, 60 * 60000);
  }
  start();
  if (mq.addEventListener) mq.addEventListener("change", start);
})();

/* ---------- sirok ekran: dva jednaka okvira odmah ispod zaglavlja, usi poravnate iznad njih, sve simetricno ---------- */
(function () {
  var g = document.querySelector(".gutters"), m = document.getElementById("mast"), de = document.documentElement;
  if (!g || !m || !window.matchMedia) return;
  var mq = window.matchMedia("(min-width: 1680px)"), L = g.querySelector(".g-l"), R = g.querySelector(".g-r");
  var eL = m.querySelector(".m-ear-l"), eR = m.querySelector(".m-ear-r"), w = document.querySelector("header.mast ~ .wrap"), q = 0;
  function place() {
    q = 0;
    if (!mq.matches || !L || !R) return;
    var cw = de.clientWidth, gw = (cw - 1240) / 2, mr = m.getBoundingClientRect(), mb = Math.max(0, mr.bottom), vh = window.innerHeight;
    var fc = document.querySelector(".sada .sada-in") || (w && w.firstElementChild), ft = fc ? fc.getBoundingClientRect().top : mb + 24, top = Math.round(Math.max(mb + 16, ft));
    var hR = R.offsetHeight || 1;
    L.style.minHeight = hR + "px";
    var h = Math.max(hR, L.offsetHeight), sc = Math.min((gw - 64) / 360, (vh - mb - 44) / h, 1.3), tiny = sc < 0.58;
    sc = Math.max(sc, 0.58);
    var ax = gw + 16 - 56 - 180 * sc;
    L.style.setProperty("--gs", sc.toFixed(3));
    R.style.setProperty("--gs", sc.toFixed(3));
    L.style.left = Math.round(ax) + "px";
    R.style.left = Math.round(cw - ax) + "px";
    L.style.top = R.style.top = top + "px";
    g.classList.toggle("g-tiny", tiny);
    var ex = tiny ? gw / 2 + 8 : ax, es = tiny ? Math.min(1.3, (gw - 24) / 264) : Math.min(1.3, sc, (ax - 12) / 132, (gw - ax) / 132);
    de.style.setProperty("--es", Math.max(es, 0.5).toFixed(3));
    m.classList.toggle("ear-off", es < 0.5);
    if (eL) eL.style.setProperty("--ex", Math.round(ex - mr.left) + "px");
    if (eR) eR.style.setProperty("--ex", Math.round(cw - ex - mr.left) + "px");
  }
  function req() { if (!q) { q = 1; requestAnimationFrame(place); } }
  addEventListener("scroll", req, { passive: true });
  addEventListener("resize", req);
  if (mq.addEventListener) mq.addEventListener("change", req);
  if (window.ResizeObserver) new ResizeObserver(req).observe(R);
  place(); setTimeout(place, 700);
})();

/* Prestiž v5: slika koja ne stigne dobija tipografsku zamenu umesto polomljene ikonice.
   30.12.2026: umanjena slika sa Vikimedije koja ne stigne prvo se jednom traži kao original, a čim neka zamena stigne, slika se i pokaže
   (ranije je original stizao, ali je ostajao sakriven iza zamene) */
(function(){function original(i){var m=!i.dataset.pal&&(i.currentSrc||i.src||"").match(/^https:\/\/(?:upload|thumb)\.wikimedia\.org\/wikipedia\/commons\/thumb\/([0-9a-f]\/[0-9a-f]{2}\/[^\/?#]+)\//);
if(!m)return false;i.dataset.pal="1";i.removeAttribute("srcset");i.src="https://upload.wikimedia.org/wikipedia/commons/"+m[1];return true}
function stigla(i){var p=i.closest(".img-x");if(p)p.classList.remove("img-x");i.classList.remove("img-bad");
if(i.dataset.pal==="2"){i.dataset.pal="1";i.style.visibility="";if(i.parentElement)i.parentElement.classList.remove("bez-slike")}}
function x(i){if(i.closest(".hero")){i.classList.add("img-bad");i.removeAttribute("alt");return}var p=i.closest(".card-ph,.row-th,.hero-link,.art-fig,.vp-art-ph,.op-ph,.res-th,.sl-th,.tl-th")||i.parentNode;if(!p)return;if(i.closest(".hero"))i.style.aspectRatio="16/9";p.classList.add("img-x");i.removeAttribute("alt")}
document.addEventListener("error",function(e){var t=e.target;if(!t||t.tagName!=="IMG")return;if(original(t))e.stopImmediatePropagation();else x(t)},true);
document.addEventListener("load",function(e){var t=e.target;if(t&&t.tagName==="IMG"&&t.naturalWidth)stigla(t)},true);
function scan(){var a=document.images;for(var k=0;k<a.length;k++){var i=a[k];if(i.complete&&i.naturalWidth===0&&i.getAttribute("src")&&!original(i))x(i)}}
if(document.readyState!=="loading")scan();else document.addEventListener("DOMContentLoaded",scan);addEventListener("load",scan)})();

/* Srbija sada: sat, vreme i kurs uživo u traci na telefonu */
(function(){var b=document.querySelector("[data-puls]");if(!b||!window.matchMedia("(max-width:760px)").matches)return;
var W={0:"vedro",1:"pretežno vedro",2:"delimično oblačno",3:"oblačno",45:"magla",48:"magla",51:"rosulja",53:"rosulja",55:"rosulja",61:"slaba kiša",63:"kiša",65:"jaka kiša",71:"slab sneg",73:"sneg",75:"jak sneg",80:"pljusak",81:"pljusak",82:"jak pljusak",95:"grmljavina"};
var S='fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
function ico(c){var cl='<path d="M7 18h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7.1 9.6 4.2 4.2 0 0 0 7 18z" '+S+'/>';
var k=c===0?'<circle cx="12" cy="12" r="4.2" '+S+'/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6" '+S+'/>':c<=2?'<circle cx="8.5" cy="8.5" r="3.2" '+S+'/><path d="M9 19h8.5a3.4 3.4 0 0 0 .5-6.76 4.7 4.7 0 0 0-8.9-1.2A3.6 3.6 0 0 0 9 19z" '+S+'/>':c<=48?cl:c<=67||(c>=80&&c<=82)?cl+'<path d="M9 20.5l-.8 1.6M13 20.5l-.8 1.6M17 20.5l-.8 1.6" '+S+'/>':c<=86?cl+'<path d="M9 21h.01M13 21h.01M17 21h.01" '+S+' stroke-width="3"/>':cl+'<path d="M12.5 17.5l-2 3h3l-2 3" '+S+'/>';
return '<svg viewBox="0 0 24 24">'+k+'</svg>'}
function q(s){return b.querySelector(s)}
function sat(){var d=new Date(new Date().toLocaleString("en-US",{timeZone:"Europe/Belgrade"}));var t=q("[data-p-time]");if(t)t.textContent="Beograd "+String(d.getHours()).padStart(2,"0")+":"+String(d.getMinutes()).padStart(2,"0")}
sat();setInterval(sat,20000);
fetch("https://api.open-meteo.com/v1/forecast?latitude=44.82&longitude=20.46&current=temperature_2m,weather_code&daily=temperature_2m_max,temperature_2m_min&timezone=Europe%2FBelgrade&forecast_days=1").then(function(r){return r.ok?r.json():null}).then(function(j){if(!j||!j.current)return;var c=j.current;
q("[data-p-temp]").textContent=Math.round(c.temperature_2m)+"°";q("[data-p-opis]").textContent=W[c.weather_code]||"";q("[data-p-ico]").innerHTML=ico(c.weather_code);
if(j.daily)q("[data-p-mm]").textContent="danas "+Math.round(j.daily.temperature_2m_min[0])+"° / "+Math.round(j.daily.temperature_2m_max[0])+"°"}).catch(function(){});
var ic=q("[data-p-ico]");if(ic&&!ic.innerHTML)ic.innerHTML=ico(3);
fetch("https://kurs.resenje.org/api/v1/rates/today").then(function(r){return r.ok?r.json():null}).then(function(j){if(!j||!j.rates)return;j.rates.forEach(function(x){var v=(x.exchange_middle/(x.parity||1)).toFixed(2).replace(".",",");if(x.code==="EUR")q("[data-p-eur]").textContent=v;if(x.code==="USD")q("[data-p-usd]").textContent="USD "+v})}).catch(function(){})})();

/* Siroki ekran: svetski sat, berze (smena SAD, Evropa, kripto; kripto uživo) i fudbal uživo (ESPN) */
(function(){var g=document.querySelector(".gutters");if(!g||!window.matchMedia||!window.matchMedia("(min-width:1680px)").matches)return;
function sat(){g.querySelectorAll("[data-g-clocks] li").forEach(function(li){try{li.querySelector("b").textContent=new Date().toLocaleTimeString("sr-RS",{timeZone:li.getAttribute("data-tz"),hour:"2-digit",minute:"2-digit",hour12:false})}catch(e){}})}
sat();setInterval(sat,15000);
var mk=g.querySelector("[data-g-mk]");
if(mk){var gr=["sad","eu","kr"],i=0;function show(k){mk.querySelectorAll(".g-tabs i").forEach(function(x){x.classList.toggle("on",x.getAttribute("data-t")===k)});mk.querySelectorAll(".g-mkl").forEach(function(x){x.classList.toggle("on",x.getAttribute("data-gr")===k)})}
setInterval(function(){i=(i+1)%gr.length;show(gr[i])},8000);
function fmt(v){return (v>=100000?Math.round(v).toLocaleString("sr-RS"):v.toLocaleString("sr-RS",{minimumFractionDigits:2,maximumFractionDigits:2})).replace(/ |\./g," ")}
function kripto(){fetch("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd&include_24hr_change=true").then(function(r){return r.ok?r.json():null}).then(function(j){if(!j)return;
[["BTC-USD","bitcoin"],["ETH-USD","ethereum"],["SOL-USD","solana"]].forEach(function(p){var li=mk.querySelector('[data-sym="'+p[0]+'"]'),d=j[p[1]];if(!li||!d)return;var b=li.querySelector("b"),e=li.querySelector("em"),n="$"+fmt(d.usd);if(b.textContent!==n){b.textContent=n;li.classList.remove("g-flash");void li.offsetWidth;li.classList.add("g-flash")}
var c=d.usd_24h_change||0;e.textContent=(c>=0?"+":"")+c.toFixed(2).replace(".",",")+"%";e.className=c>=0?"up":"dn"})}).catch(function(){})}
kripto();setInterval(kripto,60000)}
var ft=g.querySelector("[data-g-ft]");
if(ft){/* Fudbal danas v2: jedna liga otvorena u isto vreme; rezultati i brojaci uzivo osvezavaju se svakog minuta */
var lgs=[].slice.call(ft.querySelectorAll("details.g-lg"));
lgs.forEach(function(d){d.addEventListener("toggle",function(){if(d.open)lgs.forEach(function(x){if(x!==d&&x.open)x.open=false})})});
function bedz(n){return '<em class="g-lv"><i></i>'+n+' uživo</em>'}
function brojaci(){var uk=0,uz=0;lgs.forEach(function(d){var n=d.querySelectorAll(".g-m").length,l=d.querySelectorAll(".g-uzivo").length,c=d.querySelector("[data-lg-c]");uk+=n;uz+=l;if(c)c.innerHTML=l?bedz(l):'<span class="g-n">'+n+'</span>'});
var su=ft.querySelector("[data-g-ft-sum]");if(su&&uz)su.innerHTML=bedz(uz)}
function osvezi(){if(document.hidden)return;var lige={};ft.querySelectorAll("[data-ev]").forEach(function(li){lige[li.getAttribute("data-ev").split(":")[0]]=1});
Object.keys(lige).forEach(function(k){fetch("https://site.api.espn.com/apis/site/v2/sports/soccer/"+k+"/scoreboard").then(function(r){return r.ok?r.json():null}).then(function(j){if(!j||!j.events)return;j.events.forEach(function(e){var li=ft.querySelector('[data-ev="'+k+":"+e.id+'"]');if(!li)return;var c=e.competitions[0],t={};c.competitors.forEach(function(x){t[x.homeAway]=x});var st=e.status.type,s=st.state==="in"?"uzivo":st.completed?"kraj":"uskoro";if(s==="uskoro"&&/POSTPONED|CANCELED/.test(st.name||""))s="odlozeno";
li.className="g-m g-"+s;var sc=li.querySelector(".g-sc");if(s==="uzivo"||s==="kraj")sc.innerHTML=(t.home.score||"0")+"<i>:</i>"+(t.away.score||"0");li.querySelector(".g-st").textContent=s==="uzivo"?(e.status.displayClock||"uživo"):s==="kraj"?"kraj":s==="odlozeno"?"odloženo":"";
if(s==="kraj"){li.querySelector(".g-td").classList.toggle("g-w",!!t.home.winner);li.querySelector(".g-tg").classList.toggle("g-w",!!t.away.winner)}});brojaci()}).catch(function(){})})}
setInterval(osvezi,60000);setTimeout(osvezi,3000)}})();

/* SLUŠAJ TEKST: glas Prestonice (ElevenLabs preko /api/zvuk, pravi se na prvi klik i čuva);
   ako servis nije dostupan, čita glas pregledača. Premotavanje 15 s nazad i napred, brzina, traka. */
(function(){var z=document.querySelector("[data-zvuk]");if(!z)return;
var go=z.querySelector("[data-zv-go]"),ctl=z.querySelector(".zv-ctl"),bar=z.querySelector("[data-zv-bar]"),cur=z.querySelector("[data-zv-cur]"),dur=z.querySelector("[data-zv-dur]"),sub=z.querySelector("[data-zv-sub]"),spB=z.querySelector("[data-zv-sp]");
var brz=[1,1.25,1.5,0.85],bi=0,au=null,mod="",drag=false;
function mm(s){s=Math.max(0,Math.floor(s||0));return Math.floor(s/60)+":"+String(s%60).padStart(2,"0")}
function delovi(){var a=[],h=document.querySelector(".art-head h1"),l=document.querySelector(".art-lead");if(h)a.push({t:h.textContent.trim(),el:h});if(l)a.push({t:l.textContent.trim(),el:l});
document.querySelectorAll(".art-body > p, .art-body > .art-h").forEach(function(p){var t=p.textContent.trim();if(t)a.push({t:t,el:p})});return a}
/* rezervni glas pregledača, rečenicu po rečenicu */
var R=null;function rez(){mod="";au=null;z.classList.remove("on");sub.textContent="glas Prestonice trenutno nije dostupan, pokušaj kasnije";return;/* Daniel 5.12.2026: samo glas Prestonice, nikad glas pregledača */
mod="tts";var rec=[];delovi().forEach(function(d){(d.t.match(/[^.!?…]+[.!?…]*["“”»]?\s*/g)||[d.t]).forEach(function(s){s=s.trim();if(s)rec.push({t:s,el:d.el})})});
var gl=speechSynthesis.getVoices().filter(function(v){return /^(sr|hr|bs)/i.test(v.lang)})[0];
var uk=rec.reduce(function(x,r){return x+r.t.length},0)||1;
R={rec:rec,i:0,gl:gl,uk:uk,pre:function(i){var s=0;for(var k=0;k<i;k++)s+=rec[k].t.length;return s}};
sub.textContent=gl?"glas pregledača":"glas pregledača (bez srpskog glasa)";dur.textContent=mm(uk/15);ctl.hidden=false;govori()}
function oznaci(el){document.querySelectorAll(".zv-reading").forEach(function(x){x.classList.remove("zv-reading")});if(el)el.classList.add("zv-reading")}
function govori(){speechSynthesis.cancel();if(!R||R.i>=R.rec.length){z.classList.remove("on");oznaci(null);return}
var r=R.rec[R.i],u=new SpeechSynthesisUtterance(r.t);if(R.gl)u.voice=R.gl;u.lang=R.gl?R.gl.lang:"sr-RS";u.rate=brz[bi];
u.onend=function(){if(mod!=="tts"||!z.classList.contains("on"))return;R.i++;govori()};oznaci(r.el);z.classList.add("on");
var p=R.pre(R.i)/R.uk;bar.value=Math.round(p*1000);cur.textContent=mm(R.pre(R.i)/15);speechSynthesis.speak(u)}
function ttsSkok(sek){if(!R)return;var cilj=Math.max(0,R.pre(R.i)+sek*15),s=0,k=0;for(;k<R.rec.length;k++){if(s+R.rec[k].t.length>cilj)break;s+=R.rec[k].t.length}R.i=Math.min(k,R.rec.length-1);govori()}
/* glas Prestonice */
function start(){z.classList.add("ucitava");sub.textContent="priprema glasa…";
au=new Audio();au.preload="auto";var gotovo=false,t=setTimeout(function(){if(!gotovo){au.pause();au=null;z.classList.remove("ucitava");rez()}},60000);
au.addEventListener("canplay",function(){if(gotovo)return;gotovo=true;clearTimeout(t);mod="au";z.classList.remove("ucitava");ctl.hidden=false;sub.textContent="glas Prestonice";au.playbackRate=brz[bi];au.play().catch(function(){})});
au.addEventListener("error",function(){if(gotovo)return;gotovo=true;clearTimeout(t);au=null;z.classList.remove("ucitava");rez()});
au.addEventListener("play",function(){z.classList.add("on")});au.addEventListener("pause",function(){z.classList.remove("on")});au.addEventListener("ended",function(){z.classList.remove("on")});
au.addEventListener("timeupdate",function(){if(drag||!au)return;cur.textContent=mm(au.currentTime);if(isFinite(au.duration)){dur.textContent=mm(au.duration);bar.value=Math.round(au.currentTime/au.duration*1000)}});
au.src="/api/zvuk?u="+encodeURIComponent(z.getAttribute("data-zvuk"));au.load()}
go.addEventListener("click",function(){if(!mod&&!au){start();return}
if(mod==="au"&&au){au.paused?au.play():au.pause();return}
if(mod==="tts"){if(z.classList.contains("on")){speechSynthesis.cancel();z.classList.remove("on")}else govori()}});
z.querySelectorAll("[data-zv-sk]").forEach(function(b){b.addEventListener("click",function(){var s=+b.getAttribute("data-zv-sk");if(mod==="au"&&au){au.currentTime=Math.max(0,Math.min((au.duration||1e9)-0.2,au.currentTime+s))}else if(mod==="tts")ttsSkok(s)})});
bar.addEventListener("input",function(){drag=true;if(mod==="au"&&au&&isFinite(au.duration))cur.textContent=mm(bar.value/1000*au.duration)});
bar.addEventListener("change",function(){drag=false;if(mod==="au"&&au&&isFinite(au.duration))au.currentTime=bar.value/1000*au.duration;else if(R){var cilj=bar.value/1000*R.uk,s=0,k=0;for(;k<R.rec.length;k++){if(s+R.rec[k].t.length>cilj)break;s+=R.rec[k].t.length}R.i=Math.min(k,R.rec.length-1);govori()}});
spB.addEventListener("click",function(){bi=(bi+1)%brz.length;spB.textContent=String(brz[bi]).replace(".",",")+"×";if(au)au.playbackRate=brz[bi];else if(mod==="tts"&&z.classList.contains("on"))govori()});
addEventListener("pagehide",function(){if("speechSynthesis" in window)speechSynthesis.cancel()});
if("speechSynthesis" in window)speechSynthesis.getVoices()})();

/* newsletter u podnožju */
(function(){document.querySelectorAll("form.nl-inline").forEach(function(f){f.addEventListener("submit",function(e){e.preventDefault();var i=f.querySelector("input[type=email]"),m=f.querySelector("[role=status]"),v=(i.value||"").trim();if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)){m.textContent="Upišite ispravnu e-adresu, npr. ime@domen.rs";m.className="f5-nl-msg err";i.focus();return}var a=f.getAttribute("data-action");if(!a){m.textContent="Hvala! Javljamo vam se sa prvim izdanjem.";m.className="f5-nl-msg ok";f.classList.add("done");return}var d=new FormData();d.append("email",v);fetch(a,{method:"POST",body:d,mode:"no-cors"}).then(function(){m.textContent="Hvala! Proverite sanduče i potvrdite prijavu.";m.className="f5-nl-msg ok";f.classList.add("done")},function(){m.textContent="Prijava trenutno ne prolazi. Pokušajte ponovo.";m.className="f5-nl-msg err"})})})})();

/* ---------- mreže ispod imena: dodir na ikonu spušta pregled poslednjih objava (Daniel 6.12.2026) ---------- */
(function () {
  var box = document.getElementById("mprev"); if (!box) return;
  var btns = [].slice.call(document.querySelectorAll("[data-mprev]")); if (!btns.length) return;
  var ROOT = document.documentElement.getAttribute("data-root") || "";
  var head = box.querySelector(".mp-head"), track = box.querySelector(".mp-track"), ic = box.querySelector(".mp-ic"),
      who = box.querySelector(".mp-who b"), sub = box.querySelector(".mp-who small"), go = box.querySelector(".mp-go"), gt = go.querySelector("span");
  var data = null, loading = null, cur = "", hideT = 0, swapT = 0;
  var RM = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var OPIS = { instagram: "Reels i vesti u slikama", youtube: "Dnevnik, Skupština danas i snimci", x: "Vesti čim izađu", tiktok: "Kratki video zapisi" };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function kad(iso) {
    var d = new Date(iso), s = (Date.now() - d.getTime()) / 1000; if (isNaN(s)) return "";
    if (s < 3600) return "pre " + Math.max(1, Math.floor(s / 60)) + " min"; if (s < 86400) return "pre " + Math.floor(s / 3600) + " h";
    if (s < 172800) return "juče"; return d.getDate() + "." + (d.getMonth() + 1) + ".";
  }
  function src(u) { return !u ? "" : /^https?:/.test(u) ? u : ROOT + u; }
  function load() {
    if (data) return Promise.resolve(data);
    if (!loading) loading = fetch(box.getAttribute("data-src"), { cache: "no-cache" }).then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (d) { data = d || {}; return data; }, function () { loading = null; data = null; return {}; });
    return loading;
  }
  var I_PLAY = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>',
      I_REEL = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 8.5h18M9 3l3 5.5M15 3l3 5.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M10 12v5l4.3-2.5z" fill="currentColor"/></svg>',
      I_HEART = '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" fill="currentColor"/></svg>',
      I_COM = '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z" fill="currentColor"/></svg>',
      I_ARR = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var I_MUTE = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M4 9.5h3.4L12 5.6v12.8l-4.6-3.9H4z" fill="currentColor"/><path d="M16.5 9.5l4 4m0-4l-4 4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
      I_SOUND = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M4 9.5h3.4L12 5.6v12.8l-4.6-3.9H4z" fill="currentColor"/><path d="M15.6 9a4.2 4.2 0 0 1 0 6M18 6.6a7.6 7.6 0 0 1 0 10.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  function slika(x, cls) { return x.i ? '<img class="' + cls + '" src="' + esc(src(x.i)) + '" alt="" loading="lazy" decoding="async" onerror="this.remove()">' : ""; }
  function kartice(k, b) {
    var L = (data && data[k]) || [], h = "", naziv = b.getAttribute("data-naziv"), nalog = b.getAttribute("data-nalog");
    if (!L.length) {
      return '<a class="mp-c mp-empty" href="' + esc(b.href) + '" target="_blank" rel="noopener"><span class="mp-e-ic">' + b.innerHTML + '</span><span class="mp-e-t"><b>Prestonica na mreži ' + esc(naziv) + '</b><small>' + esc(OPIS[k] || "") + ' · ' + esc(nalog) + '</small></span><span class="mp-e-go">Prati ' + I_ARR + '</span></a>';
    }
    L.forEach(function (x, n) {
      var st = ' style="--n:' + n + '"', t = esc(x.t), when = '<span class="mp-when">' + esc(kad(x.d)) + '</span>';
      if (k === "instagram" || k === "youtube") h += '<a class="mp-c mp-ig' + (k === "youtube" || x.n ? " mp-short" : "") + '" href="' + esc(x.u) + '" target="_blank" rel="noopener"' + st + '><span class="mp-ph">' + slika(x, "") + '</span><span class="mp-sh"></span>' + (k === "youtube" ? '<span class="mp-badge mp-yb">' + I_PLAY + '</span>' : x.r ? '<span class="mp-badge">' + I_REEL + '</span>' : "") + '<span class="mp-cap"><b>' + t + '</b><span class="mp-meta">' + when + (x.l ? '<span>' + I_HEART + x.l + '</span>' : "") + (x.c ? '<span>' + I_COM + x.c + '</span>' : "") + '</span></span></a>';
      else if (k === "youtube") h += '<a class="mp-c mp-yt" href="' + esc(x.u) + '" target="_blank" rel="noopener"' + st + '><span class="mp-ph">' + slika(x, "") + '<span class="mp-play">' + I_PLAY + '</span></span><span class="mp-txt"><b>' + t + '</b>' + when + '</span></a>';
      else h += '<a class="mp-c mp-xp" href="' + esc(x.u) + '" target="_blank" rel="noopener"' + st + '><span class="mp-xh"><span class="mp-av">P<i>.</i></span><span><b>Prestonica</b><small>' + esc(nalog) + ' · ' + esc(kad(x.d)) + '</small></span></span><span class="mp-xt">' + t + '</span>' + (x.i ? '<span class="mp-xi">' + slika(x, "") + '</span>' : "") + '</a>';
    });
    return h + '<a class="mp-c mp-all" href="' + esc(b.href) + '" target="_blank" rel="noopener" style="--n:' + L.length + '"><span class="mp-all-ic">' + b.innerHTML + '</span><b>Sve objave</b><small>' + esc(nalog) + '</small><span class="mp-all-go">' + I_ARR + '</span></a>';
  }
  function popuni(k, b) {
    box.setAttribute("data-k", k); ic.innerHTML = b.innerHTML; who.textContent = b.getAttribute("data-naziv"); sub.textContent = b.getAttribute("data-nalog") + " · " + (OPIS[k] || "");
    go.href = b.href; gt.textContent = "Otvori " + b.getAttribute("data-naziv");
    track.innerHTML = '<span class="mp-load"><i></i><i></i><i></i></span>';
    load().then(function () { if (cur !== k) return; track.innerHTML = kartice(k, b); track.scrollLeft = 0; track.classList.remove("in"); void track.offsetWidth; track.classList.add("in"); });
  }
  function otvori(k, b) {
    clearTimeout(hideT); clearTimeout(swapT);
    btns.forEach(function (x) { var on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-expanded", on ? "true" : "false"); });
    if (cur && box.classList.contains("on")) {
      cur = k; box.classList.add("swap");
      swapT = setTimeout(function () { popuni(k, b); box.classList.remove("swap"); }, RM ? 0 : 140);
      return;
    }
    cur = k; popuni(k, b); box.hidden = false; void box.offsetWidth; box.classList.add("on");
    setTimeout(function () {
      var r = box.getBoundingClientRect(), vh = window.innerHeight;
      if (r.bottom > vh - 12) window.scrollBy({ top: r.bottom - vh + 24, behavior: RM ? "auto" : "smooth" });
    }, RM ? 0 : 380);
  }
  function zatvori() {
    if (!cur) return; cur = "";
    btns.forEach(function (x) { x.classList.remove("on"); x.setAttribute("aria-expanded", "false"); });
    box.classList.remove("on"); hideT = setTimeout(function () { box.hidden = true; track.innerHTML = ""; }, RM ? 0 : 460);
  }
  btns.forEach(function (b) {
    b.addEventListener("click", function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
      e.preventDefault(); var k = b.getAttribute("data-mprev");
      if (cur === k) zatvori(); else otvori(k, b);
    });
    b.addEventListener("pointerenter", function () { load(); }, { once: true });
  });
  box.querySelector(".mp-x").addEventListener("click", zatvori);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && cur) zatvori(); });
  /* uskoro: kratak znak umesto akcije */
  [].slice.call(document.querySelectorAll(".msoc .ms-soon, .dk .dk-soon")).forEach(function (s) {
    s.addEventListener("click", function () { s.classList.remove("ping"); void s.offsetWidth; s.classList.add("ping"); });
  });
  if ("requestIdleCallback" in window) requestIdleCallback(function () { load(); }, { timeout: 4000 });
})();

/* ---------- SRBIJA SADA: živi tok najaktuelnijeg, vrti se sam (Daniel 6.12.2026) ---------- */
(function () {
  var box = document.querySelector("[data-sada]"); if (!box) return;
  if (document.documentElement.classList.contains("uz-ekran")) return;
  var ROOT = document.documentElement.getAttribute("data-root") || "";
  var slot = box.querySelector(".sada-slot"), bars = box.querySelector(".sada-bars"),
      lista = box.querySelector(".sada-lista"), rubEl = box.querySelector(".sada-rub"),
      stage = box.querySelector(".sada-stage"), timeEl = box.querySelector("[data-sada-time]"),
      cntEl = box.querySelector("[data-sada-n]"), satEl = box.querySelector("[data-sada-sat]");
  // živi sat sa sekundama, beogradsko vreme
  function sat() {
    if (!satEl) return;
    try { satEl.textContent = new Date().toLocaleTimeString("sr-RS", { timeZone: "Europe/Belgrade", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }); } catch (e) {}
  }
  sat(); setInterval(sat, 1000);
  // snimak: slika ostaje dok YouTube stvarno ne krene; ako snimak ne može da se pusti (greška, blokada), ostaje slika, bez crnog ekrana
  function yt(f, ph) {
    if (!f || !ph) return;
    f.addEventListener("load", function () {
      try { f.contentWindow.postMessage(JSON.stringify({ event: "listening", id: 1, channel: "widget" }), "*"); } catch (e) {}
    });
    setTimeout(function () { if (f.isConnected && !ph.classList.contains("igra")) { f.remove(); ph.classList.remove("sada-film", "st-film"); } }, 7000);
  }
  window.addEventListener("message", function (e) {
    if (!/youtube(-nocookie)?\.com$/.test((e.origin || "").replace(/^https?:\/\/(www\.)?/, ""))) return;
    var d; try { d = typeof e.data === "string" ? JSON.parse(e.data) : e.data; } catch (x) { return; }
    if (!d || !d.event) return;
    var fs = document.querySelectorAll(".sada-ph iframe, .st-ph iframe"), f = null;
    for (var i = 0; i < fs.length; i++) if (fs[i].contentWindow === e.source) { f = fs[i]; break; }
    if (!f) return;
    var ph = f.parentNode, st = d.event === "onStateChange" ? d.info : (d.info && d.info.playerState);
    if (d.event === "onError") { f.remove(); ph.classList.remove("sada-film", "st-film", "igra"); return; }
    if (st === 1 || (d.info && d.info.currentTime > 0.2)) ph.classList.add("igra");
  });
  var RM = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var I_MUTE = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M4 9.5h3.4L12 5.6v12.8l-4.6-3.9H4z" fill="currentColor"/><path d="M16.5 9.5l4 4m0-4l-4 4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
      I_SOUND = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M4 9.5h3.4L12 5.6v12.8l-4.6-3.9H4z" fill="currentColor"/><path d="M15.6 9a4.2 4.2 0 0 1 0 6M18 6.6a7.6 7.6 0 0 1 0 10.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  var STEDI = !!(navigator.connection && (navigator.connection.saveData || /2g/.test(navigator.connection.effectiveType || "")));
  var TRAJ = 9000, TRAJ_V = 16000, stavke = [], n = 0, t = 0, stop = false, krug = 0, ton = false;

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function kad(iso) {
    var d = new Date(iso), s = (Date.now() - d.getTime()) / 1000; if (isNaN(s)) return "";
    if (s < 60) return "upravo"; if (s < 3600) return "pre " + Math.floor(s / 60) + " min";
    if (s < 86400) return "pre " + Math.floor(s / 3600) + " h";
    if (s < 172800) return "juče"; return d.getDate() + "." + (d.getMonth() + 1) + ".";
  }
  function src(u) { return !u ? "" : /^https?:/.test(u) ? u : ROOT + u; }
  // sličica u listi uzima malu verziju iste fotografije, ne onu za veliki kadar
  function mala(u) {
    return src(u).replace(/(images\.unsplash\.com\/.*[?&]w=)\d+/, "$1330").replace(/(^|\/)foto\/m\//, "$1foto/s/")
      .replace(/(upload\.wikimedia\.org\/.*\/)960px-/, "$1330px-");
  }
  function href(x) { return /^https?:/.test(x.u) ? x.u : ROOT + x.u; }
  var OZNAKA = { vest: "", video: "Naš snimak", x: "Objava na X-u", skupstina: "Uživo" };
  var KLASA = { video: "v", x: "x", skupstina: "s" };
  var I_PLAY = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>';

  function karta(x) {
    var a = document.createElement("a");
    a.className = "sada-c"; a.href = href(x);
    if (/^https?:/.test(x.u)) { a.target = "_blank"; a.rel = "noopener"; }
    var oznaka = OZNAKA[x.k] || x.sn || "Vest", kl = KLASA[x.k] ? " " + KLASA[x.k] : "";
    var film = x.yt && !RM && !STEDI;
    // šablon za naše snimke (vertikalni format): zamućena podloga + snimak u ramu telefona
    var vt = !!x.yt, ifr = "";
    a.innerHTML = '<span class="sada-ph' + (film ? " sada-film" : "") + (vt ? " sada-vt" : "") + '">'
      + (vt ? '<img class="sada-bgi" src="' + esc(src(x.i || ("https://i.ytimg.com/vi/" + x.yt + "/hqdefault.jpg"))) + '" alt="" decoding="async" onerror="this.remove()">'
            + '<span class="sada-fon"><img src="https://i.ytimg.com/vi/' + esc(x.yt) + '/oar2.jpg" alt="" decoding="async" onerror="var p=this.closest(\'.sada-ph\');if(p)p.classList.add(\'sada-vt-no\');this.onerror=null;this.src=\'' + esc(src(x.i || "")) + '\'">'
        : (x.i ? '<img src="' + esc(src(x.i)) + '" alt="" fetchpriority="high" decoding="async" onerror="this.remove()">' : ""))
      + (film ? '<iframe title="" tabindex="-1" aria-hidden="true" allow="autoplay; encrypted-media" frameborder="0" src="https://www.youtube-nocookie.com/embed/'
          + esc(x.yt) + '?autoplay=1&mute=1&controls=0&loop=1&playlist=' + esc(x.yt)
          + '&playsinline=1&modestbranding=1&rel=0&disablekb=1&fs=0&iv_load_policy=3&enablejsapi=1&origin=' + encodeURIComponent(location.origin) + '"></iframe>' : "")
      + (vt ? "</span>" : "") + "</span>"
      + '<span class="sada-sh"></span>'
      + (x.k === "video" && !film ? '<span class="sada-play">' + I_PLAY + "</span>" : "")
      + '<span class="sada-no" aria-hidden="true">' + ("0" + (stavke.indexOf(x) + 1)).slice(-2) + "</span>"
      + '<span class="sada-b">'
      +   '<span class="sada-k"><b class="sada-tag' + kl + '">' + esc(oznaka) + "</b>"
      +     (x.k !== "vest" && x.sn ? '<b class="sada-tag" style="background:rgba(255,255,255,.14)">' + esc(x.sn) + "</b>" : "")
      +     '<span class="sada-when">' + esc(kad(x.d)) + "</span></span>"
      +   "<h3>" + esc(x.t) + "</h3>"
      +   (x.l ? "<p>" + esc(x.l) + "</p>" : "")
      +   (x.src && x.src.length ? '<span class="sada-iz">Izvori: ' + esc(x.src.join(", ")) + "</span>" : "")
      + "</span>";
    if (film) {
      var zv = document.createElement("button");
      zv.type = "button"; zv.className = "sada-ton"; zv.setAttribute("aria-label", "Uključi zvuk");
      zv.innerHTML = I_MUTE;
      zv.addEventListener("click", function (e) {
        e.preventDefault(); e.stopPropagation();
        var f = a.querySelector("iframe"); if (!f) return;
        ton = !ton;
        try { f.contentWindow.postMessage(JSON.stringify({ event: "command", func: ton ? "unMute" : "mute", args: [] }), "*"); } catch (x) {}
        zv.innerHTML = ton ? I_SOUND : I_MUTE;
        zv.setAttribute("aria-label", ton ? "Isključi zvuk" : "Uključi zvuk");
        zv.classList.toggle("on", ton);
        pauza(ton);
      });
      a.appendChild(zv);
      var fr = a.querySelector("iframe"); if (fr) yt(fr, fr.parentNode);
    }
    return a;
  }
  function prikazi(i, rucno) {
    if (!stavke.length) return;
    n = (i + stavke.length) % stavke.length;
    ton = false;
    var stare = [].slice.call(slot.querySelectorAll(".sada-c"));
    var nova = karta(stavke[n]); slot.appendChild(nova);
    void nova.offsetWidth; nova.classList.add("on");
    stare.forEach(function (st) {
      st.classList.remove("on"); st.classList.add("sada-out");
      var f = st.querySelector("iframe"); if (f) f.remove();
      setTimeout(function () { st.remove(); }, 600);
    });
    [].slice.call(bars.children).forEach(function (li, k) {
      li.classList.toggle("done", k < n); li.classList.remove("run");
      if (k === n) { var x = li.querySelector("i"); x.style.animation = "none"; void x.offsetWidth; x.style.animation = ""; li.classList.add("run"); }
    });
    [].slice.call(lista.querySelectorAll("button")).forEach(function (b, k) { b.classList.toggle("on", k === n); b.classList.toggle("done", k < n); });
    if (cntEl) cntEl.innerHTML = "<b>" + ("0" + (n + 1)).slice(-2) + "</b> / " + ("0" + stavke.length).slice(-2);
    var akt = lista.children[n];
    // samo traka sa listom se pomera vodoravno; stranica ostaje gde ju je čitalac ostavio
    if (akt && lista.scrollWidth > lista.clientWidth) {
      var cilj = akt.offsetLeft - (lista.clientWidth - akt.offsetWidth) / 2;
      try { lista.scrollTo({ left: Math.max(0, cilj), behavior: RM ? "auto" : "smooth" }); } catch (e) { lista.scrollLeft = Math.max(0, cilj); }
    }
    tajmer(rucno);
  }
  function tajmer(rucno) {
    clearTimeout(t); if (RM && !rucno) return;
    var d = (stavke[n] && stavke[n].yt && !RM && !STEDI) ? TRAJ_V : TRAJ;
    box.style.setProperty("--dur", d + "ms");
    t = setTimeout(function () { if (!stop) prikazi(n + 1); else tajmer(); }, d);
  }
  function crtaj() {
    bars.innerHTML = stavke.map(function () { return "<li><i></i></li>"; }).join("");
    box.style.setProperty("--dur", TRAJ + "ms");
    lista.innerHTML = "";
    stavke.forEach(function (x, k) {
      var li = document.createElement("li"), b = document.createElement("button");
      b.type = "button";
      b.innerHTML = '<span class="sada-ix" aria-hidden="true">' + ("0" + (k + 1)).slice(-2) + "</span>"
        + '<span class="sada-mi">' + (x.i ? '<img src="' + esc(mala(x.i)) + '" alt="" loading="lazy" onerror="this.remove()">' : "") + "</span>"
        + '<span class="sada-mt"><b>' + esc(x.t) + "</b><small>" + esc(OZNAKA[x.k] || x.sn || "Vest") + " · " + esc(kad(x.d)) + "</small></span>"
        + '<span class="sada-pr" aria-hidden="true"><i></i></span>';
      b.addEventListener("click", function () { prikazi(k, true); });
      li.appendChild(b); lista.appendChild(li);
    });
    prikazi(0);
  }
  function pauza(da) { stop = da; box.classList.toggle("sada-pause", da); if (!da) tajmer(); }
  stage.addEventListener("pointerenter", function () { pauza(true); });
  stage.addEventListener("pointerleave", function () { pauza(false); });
  stage.addEventListener("focusin", function () { pauza(true); });
  stage.addEventListener("focusout", function () { pauza(false); });
  box.querySelector(".sada-p").addEventListener("click", function () { prikazi(n - 1, true); });
  box.querySelector(".sada-n").addEventListener("click", function () { prikazi(n + 1, true); });
  stage.addEventListener("keydown", function (e) {
    if (e.key === "ArrowLeft") { e.preventDefault(); prikazi(n - 1, true); }
    if (e.key === "ArrowRight") { e.preventDefault(); prikazi(n + 1, true); }
  });
  var x0 = 0, y0 = 0;
  stage.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; pauza(true); }, { passive: true });
  stage.addEventListener("touchend", function (e) {
    var dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
    if (Math.abs(dx) > 42 && Math.abs(dx) > Math.abs(dy) * 1.5) { e.preventDefault(); prikazi(n + (dx < 0 ? 1 : -1), true); }
    pauza(false);
  });
  document.addEventListener("visibilitychange", function () { pauza(document.hidden); });

  // teme: "Beograd sada", "Politika sada"... po jedna glavna vest, kraći format; snimak se pušta samo kad je kartica na ekranu
  var temeBox = box.querySelector("[data-sada-teme]"), temeKljuc = "", temeIo = null;
  function teme(t) {
    if (!temeBox || !t.length) return;
    var kljuc = t.map(function (x) { return x.key + x.u + (x.yt || ""); }).join("|");
    if (kljuc === temeKljuc) return; temeKljuc = kljuc;
    var row = temeBox.querySelector(".st-row");
    row.innerHTML = t.map(function (x) {
      var href = x.yt ? (x.vu || x.u) : x.u;
      return '<li><a class="st-c' + (x.yt ? " st-v" : "") + '" href="' + esc(href) + '" data-yt="' + esc(x.yt || "") + '">'
        + '<span class="st-ph">' + (x.i ? '<img src="' + esc(src(x.i)) + '" alt="" loading="lazy" decoding="async" onerror="this.remove()">' : "") + "</span>"
        + '<span class="st-tag"><i></i>' + esc(x.ime) + " sada</span>"
        + (x.yt ? '<span class="st-play" aria-hidden="true"><svg viewBox="0 0 24 24" width="14" height="14"><path d="M8 5v14l11-7z" fill="currentColor"/></svg></span>' : "")
        + '<span class="st-t">' + esc(x.yt && x.vt ? x.vt : x.t) + "</span></a></li>";
    }).join("");
    temeBox.hidden = false;
    if (RM || STEDI || !("IntersectionObserver" in window)) return;
    if (temeIo) temeIo.disconnect();
    temeIo = new IntersectionObserver(function (ul) {
      ul.forEach(function (e) {
        var a = e.target, id = a.getAttribute("data-yt"), ph = a.querySelector(".st-ph"), f = ph.querySelector("iframe");
        if (e.isIntersecting && e.intersectionRatio > .7 && !f) {
          ph.insertAdjacentHTML("beforeend", '<iframe title="" tabindex="-1" aria-hidden="true" allow="autoplay; encrypted-media" frameborder="0" src="https://www.youtube-nocookie.com/embed/'
            + esc(id) + "?autoplay=1&mute=1&controls=0&loop=1&playlist=" + esc(id) + '&playsinline=1&modestbranding=1&rel=0&disablekb=1&fs=0&iv_load_policy=3&enablejsapi=1&origin=' + encodeURIComponent(location.origin) + '"></iframe>');
          ph.classList.add("st-film"); yt(ph.querySelector("iframe"), ph);
        } else if ((!e.isIntersecting || e.intersectionRatio < .3) && f) { f.remove(); ph.classList.remove("st-film", "igra"); }
      });
    }, { threshold: [0, .3, .7, 1] });
    [].slice.call(row.querySelectorAll(".st-v")).forEach(function (a) { temeIo.observe(a); });
  }

  /* EKRAN (Daniel 9.12.2026): na naslovnoj se u kadru vrti program "Prestonica uživo"
     (animacija, skice, prelaz stranice, tih zvuk na prelazu), a lista pored je njegov red vesti */
  if (box.hasAttribute("data-ekran")) {
    filEl = box.querySelector("[data-sada-fil]");
    box.classList.add("sada-ek");
    var fr = document.createElement("iframe");
    fr.className = "sada-uz"; fr.title = "Prestonica uživo, program vesti"; fr.setAttribute("allow", "autoplay; fullscreen");
    fr.src = ROOT + "uzivo.html?ekran=1";
    slot.appendChild(fr);
    var uzi = [], sviU = [], ekFil = "";
    function posalji(m) { try { fr.contentWindow.postMessage(m, location.origin); } catch (e) {} }
    function ekLista() {
      lista.innerHTML = "";
      uzi.forEach(function (x, k) {
        var li = document.createElement("li"), b = document.createElement("button");
        b.type = "button"; b.setAttribute("data-u", x.u);
        b.innerHTML = '<span class="sada-ix" aria-hidden="true">' + ("0" + (k + 1)).slice(-2) + "</span>"
          + '<span class="sada-mi">' + (x.i ? '<img src="' + esc(src(x.i)) + '" alt="" loading="lazy" onerror="this.remove()">' : "") + "</span>"
          + '<span class="sada-mt"><b>' + esc(x.t) + "</b><small>" + esc((zadnjiU && zadnjiU.rub && zadnjiU.rub[x.s]) || x.s || "Vest") + " · " + esc(x.h || kad(x.d)) + "</small></span>"
          + '<span class="sada-pr" aria-hidden="true"><i></i></span>';
        b.addEventListener("click", function () { posalji({ uz: "go", u: x.u }); });
        li.appendChild(b); lista.appendChild(li);
      });
    }
    var zadnjiU = null;
    function ekFilteri() {
      if (!filEl) return;
      var br = {}; sviU.forEach(function (x) { if (x.s) br[x.s] = (br[x.s] || 0) + 1; });
      var red = Object.keys(zadnjiU.rub || {}).filter(function (k) { return br[k] >= 2; });
      filEl.innerHTML = ['<button type="button" data-k="" class="' + (ekFil ? "" : "on") + '">Sve <i>' + sviU.length + "</i></button>"].concat(red.map(function (k) {
        return '<button type="button" data-k="' + esc(k) + '" class="' + (ekFil === k ? "on" : "") + '">' + esc(zadnjiU.rub[k]) + " <i>" + br[k] + "</i></button>";
      })).join("");
      filEl.hidden = !red.length;
    }
    if (filEl) filEl.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) return; e.stopImmediatePropagation();
      ekFil = b.getAttribute("data-k") || "";
      [].slice.call(filEl.children).forEach(function (x) { x.classList.toggle("on", x === b); });
      uzi = ekFil ? sviU.filter(function (x) { return x.s === ekFil; }) : sviU.slice();
      ekLista(); posalji({ uz: "fil", s: ekFil });
    }, true);
    // ceo ekran: pravi fullscreen kad pregledač dozvoli, inače (iPhone) kadar preko celog ekrana
    function punEkran() {
      var fs = document.fullscreenElement || document.webkitFullscreenElement;
      if (fs) { (document.exitFullscreen || document.webkitExitFullscreen).call(document); return; }
      if (slot.classList.contains("sada-full")) { slot.classList.remove("sada-full"); document.documentElement.classList.remove("sada-lock"); return; }
      var rq = slot.requestFullscreen || slot.webkitRequestFullscreen;
      var pseudo = function () { slot.classList.add("sada-full"); document.documentElement.classList.add("sada-lock"); };
      if (rq) { try { var pr = rq.call(slot); if (pr && pr.catch) pr.catch(pseudo); return; } catch (x) {} }
      pseudo();
    }
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && slot.classList.contains("sada-full")) punEkran(); });
    window.addEventListener("message", function (e) {
      if (e.origin === location.origin && e.data && e.data.uz === "full" && e.source === fr.contentWindow) { punEkran(); return; }
      if (e.origin !== location.origin || !e.data || e.data.uz !== "air" || e.source !== fr.contentWindow) return;
      var u = e.data.u, bs = [].slice.call(lista.querySelectorAll("button")), k = -1;
      box.style.setProperty("--dur", (e.data.dur || 10000) + "ms");
      bs.forEach(function (b, j) { var on = b.getAttribute("data-u") === u; b.classList.toggle("on", on); if (on) k = j; b.classList.remove("done"); });
      bs.forEach(function (b, j) { if (k >= 0 && j < k) b.classList.add("done"); var i = b.querySelector(".sada-pr i"); if (i && b.classList.contains("on")) { i.style.animation = "none"; void i.offsetWidth; i.style.animation = ""; } });
      if (cntEl) cntEl.innerHTML = k >= 0 ? "<b>" + ("0" + (k + 1)).slice(-2) + "</b> / " + ("0" + bs.length).slice(-2) : "";
      var akt = bs[k];
      if (akt) {
        var li = akt.parentNode;
        if (lista.scrollHeight > lista.clientHeight + 4) { var top = li.offsetTop - lista.clientHeight / 2 + li.offsetHeight / 2; try { lista.scrollTo({ top: Math.max(0, top), behavior: RM ? "auto" : "smooth" }); } catch (x) { lista.scrollTop = top; } }
        else if (lista.scrollWidth > lista.clientWidth + 4) { var lf = li.offsetLeft - (lista.clientWidth - li.offsetWidth) / 2; try { lista.scrollTo({ left: Math.max(0, lf), behavior: RM ? "auto" : "smooth" }); } catch (x) { lista.scrollLeft = lf; } }
      }
    });
    function ekUcitaj() {
      fetch(ROOT + "uzivo.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (d) {
        zadnjiU = d; var nove = (d.items || []).slice(0, 20);
        if (sviU.length && nove.length === sviU.length && nove.every(function (x, i) { return x.u === sviU[i].u; })) return;
        sviU = nove; uzi = ekFil ? sviU.filter(function (x) { return x.s === ekFil; }) : sviU.slice();
        ekFilteri(); ekLista();
        if (timeEl && d.gen) { var g = new Date(d.gen); if (!isNaN(g)) timeEl.textContent = ("0" + g.getHours()).slice(-2) + ":" + ("0" + g.getMinutes()).slice(-2); }
      }).catch(function () {});
      fetch(box.getAttribute("data-src"), { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (d) { teme(d.teme || []); }).catch(function () {});
    }
    lista.innerHTML = '<li class="sada-skel"><span></span><span></span><span></span></li>';
    ekUcitaj(); setInterval(ekUcitaj, 60000);
    return;
  }
  lista.innerHTML = '<li class="sada-skel"><span></span><span></span><span></span></li>';
  // filter po rubrikama (naslovna): Sve, Politika, Beograd... samo rubrike koje trenutno imaju bar 2 stavke
  var filEl = box.querySelector("[data-sada-fil]"), fil = "", zadnji = null;
  function filteri(d, sve) {
    if (!filEl) return;
    var br = {}; sve.forEach(function (x) { if (x.s) br[x.s] = (br[x.s] || 0) + 1; });
    var red = Object.keys(d.rub || {}).filter(function (k) { return br[k] >= 2; });
    if (!red.length) { filEl.hidden = true; return; }
    filEl.innerHTML = ['<button type="button" data-k="" class="' + (fil ? "" : "on") + '">Sve <i>' + sve.length + "</i></button>"].concat(red.map(function (k) {
      return '<button type="button" data-k="' + esc(k) + '" class="' + (fil === k ? "on" : "") + '">' + esc(d.rub[k]) + " <i>" + br[k] + "</i></button>";
    })).join("");
    filEl.hidden = false;
  }
  if (filEl) filEl.addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return;
    fil = b.getAttribute("data-k") || "";
    [].slice.call(filEl.children).forEach(function (x) { x.classList.toggle("on", x === b); });
    if (zadnji) primeni(zadnji, false, true);
  });
  function primeni(d, prvi, rucno) {
    var rub = box.getAttribute("data-rub") || "", sve = (d && d.stavke) || [];
    // naši Shorts su uspravni: u vodoravnom kadru bi bili samo mali telefon na sredini, pa ih ovde ne prikazujemo
    sve = sve.filter(function (x) { return !(x.yt && x.k === "video"); });
    if (rub === "naslovna") rub = "";
    var moje = rub && rub !== "naslovna" ? sve.filter(function (x) { return x.s === rub; }) : sve;
    if (moje.length < 4) { moje = sve; rub = ""; }
    if (rub && d.rub && d.rub[rub]) { rubEl.textContent = d.rub[rub]; rubEl.hidden = false; }
    if (!rub && fil) { var f = moje.filter(function (x) { return x.s === fil; }); if (f.length) moje = f; }
    var nove = moje.slice(0, 16);
    // naslovna: snimak ide prvi, da se odmah gleda (posle prenosa uživo, ako ga ima)
    if ((!rub || rub === "naslovna") && !fil) {
      var pocetak = nove.length && nove[0].uzivo ? 1 : 0;
      var vi = -1; for (var q = pocetak; q < nove.length; q++) { if (nove[q].yt) { vi = q; break; } }
      if (vi > pocetak) { var vid = nove.splice(vi, 1)[0]; nove.splice(pocetak, 0, vid); }
    }
    if (!nove.length) { if (prvi) box.remove(); return; }
    var isto = prvi || rucno ? false : nove.length === stavke.length && nove.every(function (x, i) { return x.u === stavke[i].u; });
    stavke = nove;
    if (!isto) { krug = 0; crtaj(); }
  }
  function ucitaj(prvi) {
    fetch(box.getAttribute("data-src"), { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (d) {
      zadnji = d;
      var rub = box.getAttribute("data-rub") || "";
      if (!rub || rub === "naslovna") filteri(d, (d && d.stavke) || []);
      teme(d.teme || []);
      if (timeEl && d.gen) { var g = new Date(d.gen); if (!isNaN(g)) timeEl.textContent = ("0" + g.getHours()).slice(-2) + ":" + ("0" + g.getMinutes()).slice(-2); }
      primeni(d, prvi, false);
    }, function () { if (prvi) box.remove(); });
  }
  function kreni() { ucitaj(true); setInterval(function () { ucitaj(false); }, 300000); }
  // na strani vesti blok stoji ispod teksta: podaci, slike i snimci se učitavaju tek kad mu se čitalac približi
  if (box.hasAttribute("data-dole") && "IntersectionObserver" in window) {
    var kadPridje = new IntersectionObserver(function (e) { if (e[0].isIntersecting) { kadPridje.disconnect(); kreni(); } }, { rootMargin: "900px 0px" });
    kadPridje.observe(box);
  } else kreni();
})();

/* 8.12.2026: nijedna slika ne sme ostati prazna: ako ne stigne ni original, kartica dobija mirnu podlogu u boji rubrike umesto polomljene slike */
document.addEventListener("error", function (e) {
  var i = e.target; if (!i || i.tagName !== "IMG" || i.dataset.pal === "2") return;
  i.dataset.pal = "2"; i.removeAttribute("srcset"); i.style.visibility = "hidden";
  var p = i.parentElement; if (p) p.classList.add("bez-slike");
}, true);

/* 9.12.2026: KADAR. Svaka slika se prilagođava kadru u koji ide:
   uspravna fotografija se ne seče preko glave (ceo kadar na zamućenoj podlozi),
   premala slika se ne razvlači u mutnu (prikazuje se oštra, u punoj veličini, na zamućenoj podlozi od nje same),
   a obična se seče sa težištem u gornjoj trećini, gde su lica. */
(function () {
  var SEL = ".sada-ph,.st-ph,.card-ph,.sl-th,.op-ph,.sada-mi,.row-th";
  var SEL2 = ".hero,.art-fig,.tl-th,.res-th,.vt-th,.vt-feat-ph,.uz-ph,.yt,.kg-vs";
  function kadar(i) {
    if (!i || i.tagName !== "IMG" || i.classList.contains("sada-bgi") || i.closest(".sada-fon")) return;
    var k = i.closest(SEL);
    if (!k) {
      // 17.12.2026: naslovna, slika u članku, liste i video: uspravna slika se seče ispod glave, ne preko nje
      if (i.naturalWidth && i.closest(SEL2) && i.naturalWidth / i.naturalHeight < 0.95) i.style.objectPosition = "50% 8%";
      return;
    }
    if (!i.naturalWidth) return;
    var nw = i.naturalWidth, nh = i.naturalHeight, r = nw / nh, kw = k.clientWidth, kh = k.clientHeight || 1, kr = kw / kh;
    var dpr = Math.min(window.devicePixelRatio || 1, 2), velik = kw >= 260;
    k.classList.remove("k-ceo");
    if (velik && ((r < 0.9 && kr > 1.25) || nw < kw * dpr * 0.5)) {
      // uspravna u širokom kadru ili premala: ceo kadar, oštar, na podlozi od same slike
      k.classList.add("k-ceo");
      k.style.setProperty("--k-src", 'url("' + (i.currentSrc || i.src).replace(/"/g, "%22") + '")');
    } else if (r < 0.95) {
      i.style.objectPosition = "50% 12%";
    }
  }
  document.addEventListener("load", function (e) { kadar(e.target); }, true);
  function sve() { [].slice.call(document.querySelectorAll((SEL + "," + SEL2).split(",").map(function (x) { return x + " img"; }).join(","))).forEach(function (i) { if (i.complete) kadar(i); }); }
  if (document.readyState !== "loading") sve(); else document.addEventListener("DOMContentLoaded", sve);
})();


/* ---------- jedno dugme tamno/svetlo u gornjoj traci (Daniel 17.12.2026) ---------- */
(function () {
  var html = document.documentElement, K = "prestonica-tema";
  var mq = window.matchMedia ? matchMedia("(prefers-color-scheme: dark)") : null;
  function tamno() { var t = html.getAttribute("data-theme"); return t ? t === "dark" : !!(mq && mq.matches); }
  function oznaci() {
    var d = tamno();
    document.querySelectorAll("[data-tema]").forEach(function (b) {
      b.setAttribute("aria-label", d ? "Svetla tema" : "Tamna tema"); b.setAttribute("aria-pressed", d ? "true" : "false");
    });
  }
  document.querySelectorAll("[data-tema]").forEach(function (b) {
    b.addEventListener("click", function () {
      var nova = tamno() ? "light" : "dark";
      html.classList.add("tema-prelaz");
      html.setAttribute("data-theme", nova);
      try { localStorage.setItem(K, nova); } catch (e) {}
      oznaci();
      setTimeout(function () { html.classList.remove("tema-prelaz"); }, 450);
    });
  });
  if (mq && mq.addEventListener) mq.addEventListener("change", oznaci);
  window.addEventListener("storage", function (e) {
    if (e.key === K && (e.newValue === "dark" || e.newValue === "light")) { html.setAttribute("data-theme", e.newValue); oznaci(); }
  });
  oznaci();
})();

/* ---------- Prestonica u brojkama (traka posle glavnih vesti): odbrojavanje do prave vrednosti, osvežava se sama (Daniel 17.12.2026) ---------- */
(function () {
  var box = document.querySelector("[data-brojke]"); if (!box) return;
  var el = {}; box.querySelectorAll("[data-k]").forEach(function (b) { el[b.getAttribute("data-k")] = b; });
  var RM = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function fmt(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, "."); }
  function broj(b) { return parseInt((b.textContent || "").replace(/\D/g, ""), 10) || 0; }
  function okreni(b, do_) {
    var od = broj(b); if (!do_ || do_ === od) return;
    b.classList.add("up"); setTimeout(function () { b.classList.remove("up"); }, 60);
    if (RM) { b.textContent = fmt(do_); return; }
    var t0 = 0, T = 1400;
    function k(t) { if (!t0) t0 = t; var x = Math.min(1, (t - t0) / T), e = 1 - Math.pow(1 - x, 3);
      b.textContent = fmt(od + (do_ - od) * e); if (x < 1) requestAnimationFrame(k); }
    requestAnimationFrame(k);
  }
  /* kad traka uđe u ekran, brojke kratko dolaze odozdo do stvarne vrednosti */
  if (!RM) {
    var cilj = {}; Object.keys(el).forEach(function (k) { cilj[k] = broj(el[k]); el[k].textContent = fmt(cilj[k] * 0.97); });
    var kreni = function () { Object.keys(el).forEach(function (k, i) { setTimeout(function () { okreni(el[k], cilj[k]); }, 120 * i); }); };
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (en) { if (en[0].isIntersecting) { io.disconnect(); kreni(); } }, { threshold: 0.35 });
      io.observe(box);
    } else kreni();
  }
  function osvezi() {
    if (document.hidden) return;
    fetch(box.getAttribute("data-brojke"), { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (!d) return; ["v", "p", "y"].forEach(function (k) { if (el[k] && d[k]) okreni(el[k], d[k]); }); }, function () {});
  }
  setInterval(osvezi, 60000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) osvezi(); });
})();

/* ---------- vrh rubrike: podkategorije filtriraju tekstove na strani, crta klizi do izabrane (Daniel 17.12.2026) ---------- */
(function () {
  var tabs = document.querySelector("[data-rh-tabs]"); if (!tabs) return;
  var ln = tabs.querySelector(".rh-ln"), dug = [].slice.call(tabs.querySelectorAll("button"));
  var glavna = document.querySelector("#sadrzaj .col-main"); if (!glavna) return;
  var stavke = [].slice.call(glavna.querySelectorAll("article.card, li.row"));
  var prazno = document.querySelector("[data-rh-prazno]");
  function norm(t) { return " " + (t || "").toLowerCase().replace(/đ/g, "dj").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ") + " "; }
  var tekst = stavke.map(function (s) { var h = s.querySelector("h2,h3,.card-t,.row-t"); return norm(h ? h.textContent + " " + s.textContent : s.textContent); });
  function pravila(d) { return (d.getAttribute("data-k") || "").split("|").filter(Boolean).map(function (r) {
    var cela = r.slice(-1) === "="; r = norm(cela ? r.slice(0, -1) : r).trim(); return " " + r + (cela ? " " : ""); }); }
  function pogodi(i, pr) { if (!pr.length) return true; var t = tekst[i]; for (var j = 0; j < pr.length; j++) if (t.indexOf(pr[j]) > -1) return true; return false; }
  dug.forEach(function (d) { var pr = pravila(d); d._pr = pr; if (pr.length && !stavke.some(function (s, i) { return pogodi(i, pr); })) d.hidden = true; });
  if (dug.filter(function (d) { return !d.hidden; }).length < 2) { tabs.parentNode.parentNode.hidden = true; return; }
  function crta(d, bez) { if (!ln || !d) return; if (bez) ln.style.transition = "none";
    ln.style.width = d.offsetWidth + "px"; ln.style.transform = "translateX(" + d.offsetLeft + "px)";
    if (bez) { ln.offsetWidth; ln.style.transition = ""; } }
  function izaberi(d) {
    dug.forEach(function (x) { var on = x === d; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on ? "true" : "false"); });
    crta(d);
    var l = d.offsetLeft - (tabs.clientWidth - d.offsetWidth) / 2; tabs.scrollTo({ left: Math.max(0, l), behavior: "smooth" });
    var n = 0;
    stavke.forEach(function (s, i) { var da = pogodi(i, d._pr); s.classList.toggle("rh-skr", !da); s.classList.remove("rh-ulaz");
      if (da) { n++; void s.offsetWidth; s.classList.add("rh-ulaz"); s.style.animationDelay = Math.min(n, 8) * 35 + "ms"; } });
    [].slice.call(glavna.querySelectorAll(".shead")).forEach(function (h) { var nx = h.nextElementSibling;
      h.classList.toggle("rh-skr", !!nx && !nx.querySelector("li.row:not(.rh-skr)")); });
    if (prazno) prazno.hidden = n > 0;
  }
  dug.forEach(function (d) { d.addEventListener("click", function () { izaberi(d); }); });
  var sve = document.querySelector("[data-rh-sve]"); if (sve) sve.addEventListener("click", function () { izaberi(dug[0]); });
  crta(tabs.querySelector("button.on"), true);
  window.addEventListener("resize", function () { crta(tabs.querySelector("button.on"), true); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { crta(tabs.querySelector("button.on"), true); });
})();

/* ---------- Obećanja pod lupom: tri dela strane i izbor po tome ko odlučuje (Daniel 28.12.2026) ---------- */
(function () {
  var okvir = document.querySelector("[data-obl]"); if (!okvir) return;
  var tabs = [].slice.call(okvir.querySelectorAll("[role=tab]"));
  function deo(t) { return t.getAttribute("aria-controls"); }
  function prikazi(id) {
    if (!tabs.some(function (t) { return deo(t) === id; })) id = deo(tabs[0]);
    tabs.forEach(function (t) { var on = deo(t) === id;
      t.setAttribute("aria-selected", on ? "true" : "false"); t.tabIndex = on ? 0 : -1;
      document.getElementById(deo(t)).hidden = !on; });
  }
  tabs.forEach(function (t, i) {
    t.addEventListener("click", function () { prikazi(deo(t)); try { history.replaceState(null, "", "#" + deo(t)); } catch (e) {} });
    t.addEventListener("keydown", function (e) { var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (!d) return;
      var n = tabs[(i + d + tabs.length) % tabs.length]; n.focus(); n.click(); });
  });
  var filt = [].slice.call(document.querySelectorAll(".obl-filt button")), red = [].slice.call(document.querySelectorAll(".obl-ob"));
  filt.forEach(function (b) { b.addEventListener("click", function () {
    filt.forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
    var f = b.getAttribute("data-f"); red.forEach(function (r) { r.hidden = !!f && r.getAttribute("data-k") !== f; }); }); });
  prikazi(location.hash.slice(1)); window.addEventListener("hashchange", function () { prikazi(location.hash.slice(1)); });
})();
