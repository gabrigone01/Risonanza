"""Musica per provare Risonanza senza scheda audio: brani sintetici per stile (dance, rock, urban, pop, lento, acustico,
classica, silenzio) o un file audio. Suona dentro l'app in tempo reale (Player) o verifica l'analisi in un attimo
(offline_check / analizza_file).
"""
import os
import shutil
import subprocess
import tempfile
import threading
import time
import wave

import numpy as np

SR = 44100


# =========================================================================== strumenti sintetici
def _env(n, att, dec, sr=SR):
    t = np.arange(n) / sr
    return np.minimum(1.0, t / max(att, 1e-4)) * np.exp(-t / dec)


def kick(sr=SR, dur=0.35):
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = 45 + 110 * np.exp(-t / 0.04)
    return np.sin(2 * np.pi * np.cumsum(f) / sr) * _env(n, 0.002, 0.12) * 0.9


def snare(rng, sr=SR, dur=0.25):
    n = int(dur * sr)
    t = np.arange(n) / sr
    noise = rng.standard_normal(n) * _env(n, 0.001, 0.06)
    tone = np.sin(2 * np.pi * 190 * t) * _env(n, 0.001, 0.05)
    return (noise * 0.45 + tone * 0.4)


def hat(rng, sr=SR, dur=0.06, open_=False):
    n = int((0.25 if open_ else dur) * sr)
    x = rng.standard_normal(n)
    x = np.diff(np.concatenate([[0], x]))            # passa-alto grezzo
    return x * _env(n, 0.0005, 0.08 if open_ else 0.015) * 0.18


def tone(freq, dur, sr=SR, harm=(1.0, 0.5, 0.25), att=0.01, dec=None, vib=0.0):
    n = int(dur * sr)
    t = np.arange(n) / sr
    ph = 2 * np.pi * freq * t + (vib * np.sin(2 * np.pi * 5.5 * t) if vib else 0)
    x = sum(a * np.sin((k + 1) * ph) for k, a in enumerate(harm))
    e = np.minimum(1.0, t / att) * (np.exp(-t / dec) if dec else np.minimum(1.0, (dur - t) / 0.08).clip(0))
    return x * e / sum(harm)


def _mix(buf, x, at):
    i = int(at)
    if i >= len(buf):
        return
    m = min(len(x), len(buf) - i)
    buf[i:i + m] += x[:m]


def midi_hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


CHORDS_MAJ = [[0, 4, 7], [9, -3 + 12, 4 + 12 - 12], [5, 9, 12], [7, 11, 14]]   # I vi IV V (grezzi)
PROG = [[48, 52, 55], [45, 48, 52], [41, 45, 48], [43, 47, 50]]               # C Am F G


def brano(stile, dur, seed=0, sr=SR):
    """Un pezzo sintetico tipico dello stile (mono float32, -1..1)."""
    rng = np.random.default_rng(seed)
    n = int(dur * sr)
    out = np.zeros(n, np.float64)
    if stile == "silenzio":
        return (rng.standard_normal(n) * 1e-4).astype(np.float32)
    bpm = {"dance": 126, "rock": 140, "urban": 88, "pop": 108, "lento": 70, "acustico": 120, "classica": 72}[stile]
    beat = 60 / bpm * sr
    K, rngs = kick(sr), rng
    nb = int(n / beat) + 1
    for b in range(nb):
        t0 = b * beat
        bar, pos = divmod(b, 4)
        chord = PROG[bar % 4]
        if stile == "dance":
            _mix(out, K, t0)
            _mix(out, hat(rngs, sr, open_=True), t0 + beat / 2)
            for s in range(4):
                _mix(out, hat(rngs, sr), t0 + s * beat / 4)
            if pos in (1, 3):
                _mix(out, snare(rngs, sr) * 0.7, t0)
            _mix(out, tone(midi_hz(chord[0] - 12), 60 / bpm * 0.45, sr, (1, 0.3), dec=0.2) * 0.6, t0 + beat / 2)
            if pos == 0:
                for c in chord:
                    _mix(out, tone(midi_hz(c + 12), 60 / bpm * 4, sr, (1, 0.6, 0.4, 0.3), att=0.05) * 0.08, t0)
        elif stile == "rock":
            if pos in (0, 2):
                _mix(out, K, t0)
            if pos == 2:
                _mix(out, K * 0.8, t0 + beat / 2)
            if pos in (1, 3):
                _mix(out, snare(rngs, sr) * 1.1, t0)
            for s in range(2):
                _mix(out, hat(rngs, sr, open_=True) * 0.8, t0 + s * beat / 2)
            # chitarra distorta: accordo di potenza saturato, ottavi
            for s in range(2):
                g = sum(tone(midi_hz(chord[0] + d - 12), 60 / bpm / 2, sr, (1, 0.7, 0.5, 0.4, 0.3), att=0.003)
                        for d in (0, 7, 12))
                _mix(out, np.tanh(g * 6) * 0.25, t0 + s * beat / 2)
            _mix(out, tone(midi_hz(chord[0] - 24), 60 / bpm, sr, (1, 0.5), dec=0.4) * 0.5, t0)
        elif stile == "urban":
            if pos == 0 or (pos == 2 and bar % 2) or pos == 1 and rng.random() < 0.3:
                _mix(out, K, t0 + (beat * 0.5 if pos == 1 else 0))
            if pos in (1, 3):
                _mix(out, snare(rngs, sr) * 0.8, t0)
            for s in range(4 if bar % 2 else 2):
                _mix(out, hat(rngs, sr) * 0.8, t0 + s * beat / (4 if bar % 2 else 2))
            if pos in (0, 2):     # 808: sinusoide lunga nei sub
                _mix(out, tone(midi_hz(chord[0] - 24), 60 / bpm * 1.6, sr, (1, 0.15), att=0.005, dec=0.8) * 0.9, t0)
            if pos == 0:
                for c in chord:
                    _mix(out, tone(midi_hz(c + 12), 60 / bpm * 4, sr, (1, 0.2), att=0.1) * 0.06, t0)
        elif stile == "pop":
            if pos in (0, 2):
                _mix(out, K * 0.8, t0)
            if pos in (1, 3):
                _mix(out, snare(rngs, sr) * 0.7, t0)
            for s in range(2):
                _mix(out, hat(rngs, sr) * 0.9, t0 + s * beat / 2)
            for c in chord:
                _mix(out, tone(midi_hz(c), 60 / bpm * 0.9, sr, (1, 0.5, 0.3), att=0.01, dec=0.5) * 0.12, t0)
            _mix(out, tone(midi_hz(chord[0] - 12), 60 / bpm * 0.9, sr, (1, 0.4), dec=0.4) * 0.4, t0)
            mel = chord[(b * 7) % 3] + 12 + (2 if b % 3 == 0 else 0)
            _mix(out, tone(midi_hz(mel), 60 / bpm * 0.8, sr, (1, 0.3, 0.1), att=0.02) * 0.15, t0)
        elif stile == "lento":
            if pos == 0:
                _mix(out, K * 0.5, t0)
            if pos == 2:
                _mix(out, snare(rngs, sr) * 0.35, t0)
            if pos == 0:
                for c in chord:
                    _mix(out, tone(midi_hz(c), 60 / bpm * 4, sr, (1, 0.4, 0.2), att=0.3) * 0.12, t0)
            _mix(out, tone(midi_hz(chord[(b % 3)] + 12), 60 / bpm * 0.95, sr, (1, 0.3), att=0.02, dec=0.9) * 0.15, t0)
            _mix(out, tone(midi_hz(chord[0] - 12), 60 / bpm, sr, (1, 0.3), dec=0.6) * 0.3, t0)
        elif stile == "acustico":     # swing: contrabbasso a quarti, spazzole, piano
            _mix(out, tone(midi_hz(chord[pos % 3] - 12), 60 / bpm * 0.9, sr, (1, 0.6, 0.2), att=0.005, dec=0.3) * 0.45, t0)
            _mix(out, hat(rngs, sr) * 0.5, t0)
            if pos in (1, 3):
                _mix(out, hat(rngs, sr) * 0.4, t0 + beat * 0.66)
            if pos in (1, 3):
                for c in chord:
                    _mix(out, tone(midi_hz(c + 12), 60 / bpm * 0.4, sr, (1, 0.5, 0.25), att=0.003, dec=0.3) * 0.1, t0)
        elif stile == "classica":     # archi: note lunghe con vibrato, attacchi lenti, dinamica che respira
            if pos == 0:
                for c in chord + [chord[0] - 12]:
                    _mix(out, tone(midi_hz(c), 60 / bpm * 4.2, sr, (1, 0.6, 0.4, 0.25, 0.15), att=0.4, vib=0.004)
                         * 0.12, t0)
            if pos in (0, 2):
                m = chord[(bar + pos) % 3] + 24
                _mix(out, tone(midi_hz(m), 60 / bpm * 2.1, sr, (1, 0.5, 0.3, 0.2), att=0.25, vib=0.006) * 0.14, t0)
    if stile == "classica":       # crescendo e diminuendo lenti
        t = np.arange(n) / sr
        out *= 0.25 + 0.75 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 20 - 1.5))
    out /= max(1e-6, np.abs(out).max()) / 0.8
    return out.astype(np.float32)


TUTTI = ["silenzio", "dance", "rock", "urban", "pop", "lento", "acustico", "classica", "silenzio"]
ATTESO = {"silenzio": "ATTESA", "dance": "DANCE", "rock": "ROCK", "urban": "URBAN", "pop": "POP", "lento": "LENTO",
          "acustico": "ACUSTICO", "classica": "CLASSICA"}


# =========================================================================== file audio
def leggi_audio(path, sr=SR):
    """File audio -> mono float32 a sr. WAV con la libreria standard; altri formati con afconvert (macOS) o ffmpeg."""
    tmp = None
    nativo = path.lower().endswith(".wav")
    if nativo:                                    # WAV in virgola mobile o compressi: wave non li legge
        try:
            wave.open(path).close()
        except (wave.Error, EOFError):
            nativo = False
    if not nativo:
        tmp = tempfile.mktemp(suffix=".wav")
        if shutil.which("afconvert"):
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{sr}", "-c", "1", path, tmp], check=True,
                           capture_output=True)
        elif shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", str(sr), tmp], check=True)
        else:
            raise ValueError("per questo formato serve ffmpeg (o un file .wav)")
        path = tmp
    try:
        with wave.open(path) as w:
            ch, sw, fr = w.getnchannels(), w.getsampwidth(), w.getframerate()
            raw = w.readframes(w.getnframes())
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    if sw == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        x = ((b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
             << 8 >> 8).astype(np.float32) / 8388608
    elif sw == 4:
        x = np.frombuffer(raw, "<i4").astype(np.float32) / 2147483648
    else:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    x = x.reshape(-1, ch).mean(axis=1)
    if fr != sr:                                  # ricampionamento lineare (basta per l'analisi)
        t = np.arange(int(len(x) * sr / fr)) * fr / sr
        x = np.interp(t, np.arange(len(x)), x).astype(np.float32)
    return x


# =========================================================================== analisi offline
def analizza(x, sr=SR, passo=0.02, an=None, ogni=None):
    """Fa ascoltare x all'analizzatore senza tempo reale. ogni(t, an, mood, luce, colpi) a ogni tick.
    -> {"mood": {stile: frazione}, "bpm": mediana, "battiti": n, "colpi": n, "livelli": {..}, "an": an}"""
    from .analyzer import Analizzatore
    an = an or Analizzatore(sr)
    blk = 256
    per_tick = int(passo * sr)
    mood_c, liv_c, bpms = {}, {}, []
    nb = ncol = 0
    i = 0
    t = 0.0
    while i < len(x):
        j = min(len(x), i + per_tick)
        for k in range(i, j, blk):
            b = x[k:min(j, k + blk)]
            an.feed(b, (k + len(b)) / sr)
        i = j
        t = i / sr
        mood, luce, colpi = an.tick(t)
        nb += len(an.battiti)
        ncol += colpi
        mood_c[mood] = mood_c.get(mood, 0) + 1
        liv_c[an.livello] = liv_c.get(an.livello, 0) + 1
        if an.bpm and mood != "ATTESA":
            bpms.append(an.bpm)
        if ogni:
            ogni(t, an, mood, luce, colpi)
    tot = sum(mood_c.values()) or 1
    return {"mood": {k: v / tot for k, v in sorted(mood_c.items(), key=lambda kv: -kv[1])},
            "bpm": float(np.median(bpms)) if bpms else 0.0, "battiti": nb, "colpi": ncol,
            "livelli": {k: v / tot for k, v in sorted(liv_c.items())}, "an": an}


def offline_check(seed=1, durata=30.0, scenari=None):
    """Brani sintetici in fila nello stesso analizzatore (come un DJ che cambia pezzo):
    -> (righe di report, riconosciuti, totale)."""
    from .analyzer import Analizzatore
    an = Analizzatore(SR)
    rows, ok = [], 0
    scen = scenari or TUTTI
    for k, s in enumerate(scen):
        x = brano(s, durata, seed + k)
        r = analizza(x, an=an)
        dom = max(r["mood"], key=r["mood"].get)
        good = dom == ATTESO[s]
        ok += good
        rows.append(f"{'OK' if good else '??'} {s:<9} -> " + ", ".join(f"{m} {100 * v:.0f}%" for m, v in r["mood"].items())
                    + (f"  · {r['bpm']:.0f} BPM" if r["bpm"] and s != "silenzio" else ""))
    return rows, ok, len(scen)


# =========================================================================== in tempo reale (dentro l'app)
class Player:
    """Suona brani sintetici o un file in un thread, chiamando send(blocco, t) come una scheda audio.
    info: {"on", "scenario", "n", "tot"}; stop() per fermare. ascolta=True lo fa anche sentire (uscita predefinita)."""

    def __init__(self, send, scenari=None, durata=30.0, file=None, ascolta=False, seed=None):
        self.send = send
        self.file = file
        self.scenari = [x for x in (scenari or TUTTI) if x in ATTESO] or list(TUTTI)
        self.durata = max(5.0, min(180.0, float(durata or 30)))
        self.ascolta = ascolta
        self.info = {"on": True, "scenario": "si prepara…", "n": 0, "tot": 1 if file else len(self.scenari)}
        self._stop = threading.Event()
        self._seed = seed if seed is not None else int(time.time()) % 1000
        threading.Thread(target=self._run, daemon=True).start()

    def _brani(self):
        if self.file:
            yield os.path.basename(self.file), leggi_audio(self.file)
        else:
            for k, s in enumerate(self.scenari):
                yield s, brano(s, self.durata, self._seed + k)

    def _run(self):
        out = None
        try:
            if self.ascolta:
                try:
                    import sounddevice as sd
                    out = sd.OutputStream(samplerate=SR, channels=1, dtype="float32", blocksize=256)
                    out.start()
                except Exception:      # noqa: BLE001  (niente uscita audio: si analizza lo stesso)
                    out = None
            for n, (nome, x) in enumerate(self._brani()):
                self.info = dict(self.info, scenario=nome, n=n + 1)
                blk, start = 256, time.monotonic()
                for i in range(0, len(x), blk):
                    if self._stop.is_set():
                        return
                    b = x[i:i + blk]
                    if out is not None:
                        out.write(b.reshape(-1, 1))      # scandisce il tempo da sola
                    else:
                        wait = start + (i + len(b)) / SR - time.monotonic()
                        if wait > 0:
                            time.sleep(wait)
                    self.send(b, time.monotonic())
        except Exception as ex:          # noqa: BLE001
            self.info = dict(self.info, scenario=f"errore: {ex}")
            time.sleep(3)
        finally:
            if out is not None:
                try:
                    out.stop(); out.close()
                except Exception:        # noqa: BLE001
                    pass
            self.info = {"on": False, "scenario": "", "n": 0, "tot": 0}

    def stop(self):
        self._stop.set()
