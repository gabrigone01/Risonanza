"""Ingresso audio per i ponti verso QLC+: scheda audio + canali scelti -> blocchi mono float32 a bassa latenza.

Richiede numpy e sounddevice (PortAudio): `pip install numpy sounddevice` (su Linux anche `libportaudio2`).
A differenza di midi_in.py non è solo libreria standard: l'analisi audio in tempo reale ha bisogno di numpy.

    devs = audio_in.devices()               # [{"nome", "canali", "sr", "api", "id"}] solo ingressi
    a = audio_in.AudioInput(cb)             # cb(blocco_float32_mono, t_monotonic, picchi_per_canale)
    a.open("Minifuse 2", [0, 1])            # nome (o parte del nome) e canali (0 = ingresso 1); [] = default
    a.close()

Il blocco è la media dei canali scelti (mono o coppia stereo); `picchi` sono i picchi per canale (per i VU).
La selezione si salva per NOME (gli indici dei dispositivi cambiano quando si collega/scollega qualcosa).

AUDIO INTERNO (macOS 14.2+): la scheda TAP_NOME cattura tutto ciò che suona sul Mac (Spotify, YouTube, Music...)
con un "process tap" di Core Audio, senza driver tipo BlackHole: lo fa il programmino macos_tap.swift, compilato
da solo la prima volta con swiftc (Command Line Tools) in ~/Library/Caches/ProgettiQlc/; nell'app impacchettata è già
incluso. La prima volta macOS può chiedere il permesso di registrare l'audio di sistema.
"""
import os
import platform
import shutil
import subprocess
import sys
import threading
import time

try:
    import numpy as np
    import sounddevice as sd
    ERRORE = None
except Exception as ex:          # noqa: BLE001  (manca numpy/sounddevice o PortAudio)
    np = sd = None
    ERRORE = f"{type(ex).__name__}: {ex}"

BLOCCO = 256          # campioni per blocco (5,3 ms a 48 kHz): la latenza dell'ingresso
SR_PREFERITI = (48000, 44100)
TAP_NOME = "Audio interno del Mac"
_QUI = os.path.dirname(os.path.abspath(__file__))


def _macos_tap_ok():
    if platform.system() != "Darwin":
        return False
    try:
        v = tuple(int(x) for x in platform.mac_ver()[0].split(".")[:2])
    except ValueError:
        return False
    return v >= (14, 2) and (_tap_bin(compila=False) is not None or shutil.which("swiftc") is not None)


def _tap_bin(compila=True):
    """Eseguibile di macos_tap: incluso nell'app, già compilato nella cache, o compilato adesso dal sorgente."""
    cand = [os.path.join(getattr(sys, "_MEIPASS", ""), "macos_tap"), os.path.join(_QUI, "macos_tap")]
    for c in cand:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    src = os.path.join(_QUI, "macos_tap.swift")
    out = os.path.join(os.path.expanduser("~/Library/Caches/ProgettiQlc"), "macos_tap")
    if os.path.isfile(out) and (not os.path.isfile(src) or os.path.getmtime(out) >= os.path.getmtime(src)):
        return out
    if not compila or not os.path.isfile(src) or not shutil.which("swiftc"):
        return None
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(["swiftc", "-O", src, "-o", out], capture_output=True, text=True)
    return out if r.returncode == 0 else None


def _nome(d, apis):
    api = apis[d["hostapi"]]["name"] if apis else ""
    return d["name"] if api in ("Core Audio", "ALSA", "") else f"{d['name']} ({api})"


def devices():
    """Dispositivi con almeno un ingresso. Su Windows si tengono solo WASAPI e MME (gli altri sono doppioni)."""
    if sd is None:
        return []
    try:
        sd._terminate(); sd._initialize()     # rilegge i dispositivi collegati dopo l'avvio
    except Exception:                         # noqa: BLE001
        pass
    apis = sd.query_hostapis()
    out, seen = [], set()
    if _macos_tap_ok():
        out.append({"id": "tap", "nome": TAP_NOME, "canali": 2, "sr": 48000, "api": "Core Audio tap", "default": False})
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] < 1:
            continue
        api = apis[d["hostapi"]]["name"]
        if api in ("Windows DirectSound", "Windows WDM-KS"):
            continue
        n = _nome(d, apis)
        if n in seen:
            continue
        seen.add(n)
        out.append({"id": i, "nome": n, "canali": int(d["max_input_channels"]), "sr": int(d["default_samplerate"]),
                    "api": api, "default": i == sd.default.device[0]})
    return out


def trova(nome):
    """Dispositivo per nome esatto, poi per parte del nome; nome vuoto = ingresso predefinito del sistema."""
    devs = devices()
    if not nome:
        return next((d for d in devs if d["default"]), next((d for d in devs if d["id"] != "tap"), None))
    for d in devs:
        if d["nome"] == nome:
            return d
    low = nome.lower()
    return next((d for d in devs if low in d["nome"].lower()), None)


class AudioInput:
    """Stream d'ingresso; chiama cb(blocco, t, picchi) dal thread audio (deve essere veloce: mettere in coda)."""

    def __init__(self, cb):
        self.cb = cb
        self.stream = None
        self.dev = None
        self.canali = []
        self.sr = 48000
        self.errore = ERRORE
        self.ultimo = 0.0            # istante dell'ultimo blocco (per capire se lo stream è vivo)
        self.overflow = 0
        self._lock = threading.Lock()
        self.proc = None               # macos_tap (audio interno)

    @property
    def aperto(self):
        if self.proc is not None:      # l'audio interno manda dati solo quando qualcosa suona: conta il processo
            return self.proc.poll() is None
        return self.stream is not None and self.stream.active and time.monotonic() - self.ultimo < 1.0

    def _apri_tap(self, d, canali):
        exe = _tap_bin()
        if not exe:
            self.errore = "audio interno: serve swiftc (Command Line Tools di Xcode) per compilare macos_tap"
            return False
        p = subprocess.Popen([exe], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        riga = p.stderr.readline().decode(errors="replace").split()
        if len(riga) < 3 or riga[0] != "FORMATO":
            p.kill()
            self.errore = "audio interno non disponibile: " + " ".join(riga)
            return False
        sr, ch = int(riga[1]), int(riga[2])
        canali = [c for c in canali if c < ch] or [0]
        sel = np.array(canali)
        self.proc, self.dev, self.canali, self.sr = p, dict(d, canali=ch), canali, sr
        self.ultimo = time.monotonic()
        self.errore = None

        def leggi():
            n = BLOCCO * ch * 4
            while True:
                b = p.stdout.read(n)
                if not b:
                    break
                x = np.frombuffer(b[:len(b) // (4 * ch) * 4 * ch], np.float32).reshape(-1, ch)[:, sel]
                self.ultimo = time.monotonic()
                self.cb(x.mean(axis=1), self.ultimo, np.abs(x).max(axis=0))
        threading.Thread(target=leggi, daemon=True).start()
        return True

    def open(self, nome="", canali=None):
        self.close()
        if sd is None:
            return False
        d = trova(nome)
        if not d:
            self.errore = f"scheda audio non trovata: {nome}" if nome else "nessun ingresso audio"
            return False
        canali = [c for c in (canali or [0, 1]) if 0 <= c < d["canali"]] or [0]
        if d["id"] == "tap":
            return self._apri_tap(d, canali)
        n = max(canali) + 1
        sel = np.array(canali)

        def callback(indata, frames, tinfo, status):
            if status.input_overflow:
                self.overflow += 1
            x = indata[:, sel]
            self.ultimo = time.monotonic()
            self.cb(x.mean(axis=1).astype(np.float32), self.ultimo, np.abs(x).max(axis=0))

        err = None
        for sr in (d["sr"],) + tuple(s for s in SR_PREFERITI if s != d["sr"]):
            try:
                s = sd.InputStream(device=d["id"], channels=n, samplerate=sr, blocksize=BLOCCO, dtype="float32",
                                   latency="low", callback=callback)
                s.start()
                with self._lock:
                    self.stream, self.dev, self.canali, self.sr = s, d, canali, sr
                self.ultimo = time.monotonic()
                self.errore = None
                return True
            except Exception as ex:       # noqa: BLE001  (frequenza non supportata, dispositivo occupato, permessi)
                err = ex
        self.errore = f"{d['nome']}: {err}"
        return False

    def close(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(2)
            except Exception:             # noqa: BLE001
                self.proc.kill()
            self.proc = None
        with self._lock:
            s, self.stream = self.stream, None
        if s is not None:
            try:
                s.stop(); s.close()
            except Exception:             # noqa: BLE001
                pass

    def descrizione(self):
        if not self.dev:
            return ""
        c = self.canali
        ch = f"ingresso {c[0] + 1}" if len(c) == 1 else "ingressi " + "+".join(str(x + 1) for x in c)
        return f"{self.dev['nome']} · {ch} · {self.sr // 1000} kHz"


if __name__ == "__main__":       # elenco e misura del livello:  python3 audio_in.py [nome] [canali, es. 1,2]
    if ERRORE:
        sys.exit("manca numpy/sounddevice: " + ERRORE)
    for d in devices():
        print(f"{'*' if d['default'] else ' '} {d['nome']:<40} {d['canali']} ingressi  {d['sr']} Hz  ({d['api']})")
    if len(sys.argv) > 1:
        ch = [int(x) - 1 for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else None
        livelli = []
        a = AudioInput(lambda b, t, p: livelli.append(float(np.sqrt((b ** 2).mean()))))
        if not a.open(sys.argv[1], ch):
            sys.exit(a.errore)
        print("ascolto:", a.descrizione())
        try:
            while True:
                time.sleep(0.2)
                v = max(livelli[-40:] or [0])
                db = 20 * np.log10(v + 1e-9)
                print(f"\r{db:6.1f} dBFS {'█' * int(max(0, db + 60))}{' ' * 60}", end="", flush=True)
        except KeyboardInterrupt:
            a.close()
