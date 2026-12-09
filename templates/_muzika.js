/* Prestonica uživo: pozadinska muzika generisana u pregledaču (WebAudio).
   Bez fajlova, beskonačna, nikad ista petlja. PrestonicaMuzika(ctx, out, preset)
   -> {start(t), stop(t), duck(t), render(do)}  */
(function (G) {
  "use strict";
  function mtof(m) { return 440 * Math.pow(2, (m - 69) / 12); }

  var PRESETI = {
    // A: puls srca + sat koji kuca, tamni padovi, retki trzaji
    puls: { bpm: 92, swing: 0.08, lp: 9000,
      prog: [[50, 57, 60, 64, 65], [46, 53, 57, 60, 62], [43, 50, 53, 58, 62], [45, 52, 55, 61, 64]],
      bas: [38, 34, 31, 33] },
    // B: noćni grad, spori groove, Rhodes akordi, okrugao bas
    noc: { bpm: 84, swing: 0.16, lp: 10000,
      prog: [[57, 60, 64, 67, 71], [50, 57, 60, 65, 64], [53, 57, 60, 64, 67], [52, 56, 59, 62, 64]],
      bas: [33, 38, 41, 40] },
    // C: istraga, pulsirajuće gudače šesnaestine, dron, napetost raste
    istraga: { bpm: 108, swing: 0, lp: 9000,
      prog: [[45, 52, 57, 60, 64], [41, 48, 57, 60, 65], [43, 50, 55, 59, 62], [40, 47, 56, 59, 64]],
      bas: [33, 29, 31, 28] }
  };

  function M(ctx, out, ime) {
    var P = PRESETI[ime] || PRESETI.puls;
    var spb = 60 / P.bpm, s16 = spb / 4;
    var seed = 7 + Math.floor(Math.random() * 1000);
    function rnd() { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }

    // ---- lanac: bus -> lowpass -> kompresor -> master -> out ; reverb + delay sends
    var master = ctx.createGain(); master.gain.value = 0;
    var duckG = ctx.createGain(); duckG.gain.value = 1;
    var comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -20; comp.ratio.value = 3; comp.attack.value = 0.01; comp.release.value = 0.25;
    var lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = P.lp; lp.Q.value = 0.4;
    var bus = ctx.createGain();
    bus.connect(lp); lp.connect(comp); comp.connect(duckG); duckG.connect(master); master.connect(out);

    var rev = ctx.createConvolver();
    var len = Math.floor(ctx.sampleRate * 3.2), ir = ctx.createBuffer(2, len, ctx.sampleRate);
    for (var c = 0; c < 2; c++) { var d = ir.getChannelData(c); for (var i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 2.6); }
    rev.buffer = ir;
    var revIn = ctx.createGain(); revIn.gain.value = 1; revIn.connect(rev); rev.connect(comp);
    var dl = ctx.createDelay(2); dl.delayTime.value = spb * 0.75;
    var fb = ctx.createGain(); fb.gain.value = 0.32;
    var dlf = ctx.createBiquadFilter(); dlf.type = "lowpass"; dlf.frequency.value = 2400;
    var dlIn = ctx.createGain(); dlIn.connect(dl); dl.connect(dlf); dlf.connect(fb); fb.connect(dl); dlf.connect(bus); dlf.connect(revIn);

    var nb = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate), nd = nb.getChannelData(0);
    for (i = 0; i < nd.length; i++) nd[i] = Math.random() * 2 - 1;

    function env(g, t, a, peak, dec, end) {
      g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(peak, t + a);
      g.gain.exponentialRampToValueAtTime(0.0001, t + a + dec); if (end) g.gain.setValueAtTime(0, t + a + dec + 0.01);
    }
    function send(node, r, dly) {
      node.connect(bus);
      if (r) { var g = ctx.createGain(); g.gain.value = r; node.connect(g); g.connect(revIn); }
      if (dly) { var h = ctx.createGain(); h.gain.value = dly; node.connect(h); h.connect(dlIn); }
    }
    function pan(node, p) { if (!ctx.createStereoPanner) return node; var s = ctx.createStereoPanner(); s.pan.value = p; node.connect(s); return s; }

    // ---- instrumenti
    function kick(t, v, f0) {
      var o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.setValueAtTime(f0 || 110, t); o.frequency.exponentialRampToValueAtTime(42, t + 0.12);
      env(g, t, 0.004, v, 0.42); o.connect(g); send(g, 0.05); o.start(t); o.stop(t + 0.5);
    }
    function tick(t, v, f, d, p) {
      var s = ctx.createBufferSource(); s.buffer = nb; s.playbackRate.value = 1;
      var hp = ctx.createBiquadFilter(); hp.type = "bandpass"; hp.frequency.value = f || 7000; hp.Q.value = 1.2;
      var g = ctx.createGain(); env(g, t, 0.001, v, d || 0.04);
      s.connect(hp); hp.connect(g); send(pan(g, p || 0), 0.12); s.start(t, rnd() * 0.5); s.stop(t + (d || 0.04) + 0.05);
    }
    function snare(t, v) {
      var s = ctx.createBufferSource(); s.buffer = nb;
      var bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = 1900; bp.Q.value = 0.7;
      var g = ctx.createGain(); env(g, t, 0.006, v, 0.22);
      s.connect(bp); bp.connect(g); send(g, 0.35); s.start(t, rnd() * 0.5); s.stop(t + 0.3);
    }
    function bas(t, m, dur, v) {
      var o = ctx.createOscillator(), o2 = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
      o.type = "sine"; o2.type = "triangle"; o.frequency.value = mtof(m); o2.frequency.value = mtof(m + 12);
      var g2 = ctx.createGain(); g2.gain.value = 0.18; o2.connect(g2); g2.connect(f);
      f.type = "lowpass"; f.frequency.value = 420; o.connect(f); f.connect(g);
      g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + 0.02);
      g.gain.setTargetAtTime(v * 0.6, t + 0.05, 0.2); g.gain.setTargetAtTime(0.0001, t + dur * 0.85, 0.06);
      send(g, 0); o.start(t); o2.start(t); o.stop(t + dur + 0.4); o2.stop(t + dur + 0.4);
    }
    function pad(t, notes, dur, v, bright) {
      var f = ctx.createBiquadFilter(); f.type = "lowpass"; f.Q.value = 0.8;
      f.frequency.setValueAtTime(bright * 0.5, t); f.frequency.linearRampToValueAtTime(bright, t + dur * 0.5); f.frequency.linearRampToValueAtTime(bright * 0.6, t + dur);
      var g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + dur * 0.3);
      g.gain.setValueAtTime(v, t + dur * 0.75); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.6);
      f.connect(g); send(g, 0.55);
      notes.forEach(function (m, k) {
        [-7, 7].forEach(function (det, j) {
          var o = ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = mtof(m); o.detune.value = det + (rnd() - 0.5) * 4;
          var pg = ctx.createGain(); pg.gain.value = 0.11 / notes.length; o.connect(pg); pan(pg, (j ? 0.35 : -0.35) * (k % 2 ? 1 : -1)).connect(f);
          o.start(t); o.stop(t + dur + 0.8);
        });
      });
    }
    function pluck(t, m, v, p) {
      var o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
      o.type = "triangle"; o.frequency.value = mtof(m);
      f.type = "lowpass"; f.frequency.setValueAtTime(3200, t); f.frequency.exponentialRampToValueAtTime(500, t + 0.3);
      env(g, t, 0.003, v, 0.55); o.connect(f); f.connect(g); send(pan(g, p), 0.35, 0.45); o.start(t); o.stop(t + 0.7);
    }
    function rhodes(t, notes, dur, v) {
      notes.forEach(function (m, k) {
        var tt = t + k * 0.012;
        var car = ctx.createOscillator(), mod = ctx.createOscillator(), mg = ctx.createGain(), g = ctx.createGain();
        car.frequency.value = mtof(m); mod.frequency.value = mtof(m) * 14;
        mg.gain.setValueAtTime(mtof(m) * 1.4, tt); mg.gain.exponentialRampToValueAtTime(1, tt + 0.5);
        mod.connect(mg); mg.connect(car.frequency);
        var tr = ctx.createGain(); tr.gain.value = 1;
        var lfo = ctx.createOscillator(), lg = ctx.createGain(); lfo.frequency.value = 4.2; lg.gain.value = 0.22; lfo.connect(lg); lg.connect(tr.gain);
        g.gain.setValueAtTime(0.0001, tt); g.gain.linearRampToValueAtTime(v / notes.length, tt + 0.008);
        g.gain.setTargetAtTime(v / notes.length * 0.35, tt + 0.05, 0.6); g.gain.setTargetAtTime(0.0001, tt + dur, 0.25);
        car.connect(tr); tr.connect(g); send(pan(g, (k - 2) * 0.18), 0.45, 0.12);
        [car, mod, lfo].forEach(function (o) { o.start(tt); o.stop(tt + dur + 1.2); });
      });
    }
    function strings16(t, m, v, cut) {
      var o = ctx.createOscillator(), o2 = ctx.createOscillator(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      o.type = "sawtooth"; o2.type = "sawtooth"; o.frequency.value = mtof(m); o2.frequency.value = mtof(m); o2.detune.value = 9;
      f.type = "lowpass"; f.Q.value = 2; f.frequency.setValueAtTime(cut, t); f.frequency.exponentialRampToValueAtTime(cut * 0.35, t + s16 * 0.9);
      env(g, t, 0.006, v, s16 * 0.95);
      o.connect(f); o2.connect(f); f.connect(g); send(pan(g, (rnd() - 0.5) * 0.5), 0.3, 0.08);
      o.start(t); o2.start(t); o.stop(t + s16 + 0.1); o2.stop(t + s16 + 0.1);
    }
    function dron(t, m, dur, v) {
      var o = ctx.createOscillator(), o2 = ctx.createOscillator(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      o.type = "sawtooth"; o2.type = "sine"; o.frequency.value = mtof(m); o2.frequency.value = mtof(m - 12);
      f.type = "lowpass"; f.frequency.value = 260; o.connect(f); o2.connect(f); f.connect(g);
      g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + 1.5); g.gain.setValueAtTime(v, t + dur - 0.5); g.gain.linearRampToValueAtTime(0.0001, t + dur + 1);
      send(g, 0.3); o.start(t); o2.start(t); o.stop(t + dur + 1.1); o2.stop(t + dur + 1.1);
    }

    // ---- aranžman: jedan takt (16 šesnaestina) po koraku
    function takt(bar, t0) {
      var ch = P.prog[bar % 4], bn = P.bas[bar % 4], faza = Math.floor(bar / 8) % 4; // 0 ulaz, 1-3 puno
      var T = function (st) { return t0 + st * s16 + (st % 2 ? P.swing * s16 : 0); };
      var dur = 16 * s16;
      if (ime === "puls") {
        if (bar % 2 === 0) pad(t0, ch, dur * 2, 0.55, 1400);
        kick(T(0), 0.85); kick(T(3), 0.45, 80); if (faza) { kick(T(8), 0.7); kick(T(11), 0.35, 80); }
        for (var s = 0; s < 16; s += 2) tick(T(s), (s % 4 ? 0.06 : 0.11) * (faza ? 1 : 0.6), 8500, 0.03, 0.25);
        if (faza) { tick(T(4), 0.07, 2600, 0.09, -0.2); tick(T(12), 0.08, 2600, 0.09, -0.2); }
        bas(T(0), bn, 6 * s16, 0.5); bas(T(10), bn, 4 * s16, 0.35);
        if (faza >= 1) { var arp = [0, 3, 6, 10, 13]; for (var a = 0; a < arp.length; a++) if (rnd() < 0.75) pluck(T(arp[a]), ch[(a + bar) % ch.length] + 12, 0.11, a % 2 ? 0.4 : -0.4); }
      } else if (ime === "noc") {
        rhodes(T(0), ch, 7 * s16, 0.42); if (rnd() < 0.7) rhodes(T(10), ch.slice(1), 5 * s16, 0.28);
        kick(T(0), 0.7, 95); if (rnd() < 0.6) kick(T(7), 0.4, 90); kick(T(10), 0.55, 95);
        snare(T(4), 0.16); snare(T(12), 0.18); if (rnd() < 0.3) snare(T(15), 0.05);
        for (var h = 0; h < 16; h += 2) tick(T(h), h % 4 ? 0.045 : 0.07, 6500, 0.05, 0.3);
        bas(T(0), bn, 5 * s16, 0.55); bas(T(7), bn + (rnd() < 0.5 ? 7 : 12), 2 * s16, 0.32); bas(T(10), bn, 5 * s16, 0.42);
        if (faza >= 2 && bar % 2) pluck(T(14), ch[4] + 12, 0.07, 0.3);
      } else {
        if (bar % 4 === 0) dron(t0, bn, dur * 4, 0.28);
        var cut = 900 + (bar % 8) * 260 + faza * 200;
        for (var k = 0; k < 16; k++) strings16(T(k), (k % 4 === 3 ? ch[1] : ch[0]) + 12, k % 4 ? 0.05 : 0.08, cut);
        if (faza >= 1) for (var k2 = 0; k2 < 16; k2 += 2) strings16(T(k2), ch[2] + 12, 0.035, cut * 1.3);
        kick(T(0), 0.6, 90); if (faza >= 2) kick(T(8), 0.5, 90);
        for (var q = 0; q < 16; q++) if (q % 4 === 2 || (faza >= 1 && rnd() < 0.3)) tick(T(q), 0.06, 5200, 0.025, q % 2 ? 0.4 : -0.4);
        if (bar % 8 === 7) for (var r = 0; r < 4; r++) tick(T(12 + r), 0.03 + r * 0.02, 3000, 0.08, 0);
        if (faza >= 2 && bar % 2 === 0) pad(t0, ch.slice(2), dur * 2, 0.25, 1800);
      }
    }

    var bar = 0, next = 0, timer = null, VOL = 0.4;
    function sched() {
      while (next < ctx.currentTime + 0.6) { takt(bar, next); bar++; next += 16 * s16; }
    }
    return {
      start: function (t, f) {
        t = Math.max(t || 0, ctx.currentTime); next = t + 0.05;
        master.gain.cancelScheduledValues(t); master.gain.setValueAtTime(master.gain.value, t); master.gain.linearRampToValueAtTime(VOL, t + (f || 2.5));
        if (!timer && !(ctx instanceof (G.OfflineAudioContext || Object))) { sched(); timer = setInterval(sched, 150); }
      },
      // meko utišavanje za f sekundi, pa gašenje (raspored traje dok se ne utiša, da nema rupe)
      stop: function (f) {
        f = f || 0.8; var t = ctx.currentTime; master.gain.cancelScheduledValues(t); master.gain.setValueAtTime(master.gain.value, t); master.gain.linearRampToValueAtTime(0.0001, t + f);
        setTimeout(function () { if (timer) { clearInterval(timer); timer = null; } try { master.disconnect(); } catch (e) {} }, f * 1000 + 900);
      },
      // spusti muziku tokom prelaza između vesti, pa je vrati
      duck: function (t, koliko, trajanje) {
        t = t || ctx.currentTime; var g = duckG.gain;
        g.cancelScheduledValues(t); g.setValueAtTime(g.value, t); g.linearRampToValueAtTime(koliko || 0.45, t + 0.08);
        g.linearRampToValueAtTime(1, t + (trajanje || 0.9));
      },
      // offline: rasporedi sve unapred (za pregled / snimak)
      render: function (doS) {
        master.gain.setValueAtTime(0, 0); master.gain.linearRampToValueAtTime(VOL, 2.5);
        master.gain.setValueAtTime(VOL, doS - 3); master.gain.linearRampToValueAtTime(0.0001, doS);
        var t = 0.05; while (t < doS) { takt(bar, t); bar++; t += 16 * s16; }
      },
      setVol: function (v) { VOL = v; }
    };
  }
  M.preseti = Object.keys(PRESETI);
  G.PrestonicaMuzika = M;
})(window);
