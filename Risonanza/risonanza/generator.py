"""Genera Risonanza.qxw dalla fila di fari descritta in rig.json (qualsiasi numero e tipo di fari della libreria
QLC+: RGB/RGBW/RGBA, CMY, ruota colori, solo dimmer; teste mobili a terra o appese, con limiti di movimento).

Contenuto: 8 stili musicali x 3 livelli di energia (calmo, medio, pieno): movimento delle teste + gobo/prismi;
le "tessere" di colore (una scena per faro x colore x intensità x dissolvenza) che il motore dei giochi del ponte
(giochi.py) accende e spegne passo dopo passo sul battito; 24 colori fissi; 6 momenti; interruttori; effetti.
Le tavolozze (4 per stile) sono qui in STILI ma le usa il ponte.
Le ID dei widget usati dal ponte e la descrizione dei pulsanti (per la pagina web) finiscono in vc_ids.json.
Di solito la rigenerazione la fa l'app quando salvi dalle impostazioni (/config);
a mano:  python3 Risonanza/scripts/genera_risonanza.py      (con QLC+ chiuso)
Formato QLC+ 4 (si lavora solo con QLC+ 4.14).
"""
import json, os, random
import xml.etree.ElementTree as ET

from . import paths
from ._shared import qxf

OUT = paths.QXW_FILE
IDS = paths.IDS_FILE
RIG = paths.RIG_FILE

# --------------------------------------------------------------------------- palette: intento (R, G, B, A)
# Tutto il cerchio dei colori (passi di ~15°), pastelli, colori profondi e tre bianchi. A = ambra/bianco del faro:
# nei fari senza quel canale viene ripiegato su R+G(+B) (vedi _tools/qxf.py).
PAL = {
    # cerchio dei colori, saturi
    "Rosso": (255, 0, 0, 0), "Vermiglio": (255, 40, 0, 0), "Arancio": (255, 90, 0, 0), "Ambra": (255, 130, 0, 120),
    "Oro": (255, 170, 0, 60), "Giallo": (255, 230, 0, 0), "Lime": (170, 255, 0, 0), "Chartreuse": (110, 255, 0, 0),
    "Verde": (0, 255, 0, 0), "Smeraldo": (0, 255, 90, 0), "Acquamarina": (0, 255, 170, 0), "Turchese": (0, 255, 220, 0),
    "Ciano": (0, 230, 255, 0), "Azzurro": (0, 150, 255, 0), "Blu cobalto": (0, 70, 255, 0), "Blu": (0, 0, 255, 0),
    "Indaco": (50, 0, 255, 0), "Viola": (120, 0, 255, 0), "UV": (90, 0, 255, 0), "Ametista": (170, 0, 255, 0),
    "Porpora": (210, 0, 255, 0), "Magenta": (255, 0, 220, 0), "Fucsia": (255, 0, 140, 0),
    "Rosa shocking": (255, 0, 90, 0), "Cremisi": (255, 0, 45, 0),
    # pastelli
    "Rosa": (255, 60, 140, 0), "Rosa cipria": (255, 120, 150, 60), "Pesca": (255, 140, 80, 120), "Lavanda": (170, 120, 255, 40),
    "Celeste": (110, 180, 255, 40), "Menta chiara": (120, 255, 190, 40), "Limone chiaro": (255, 255, 120, 80),
    "Lilla": (220, 150, 255, 40), "Corallo": (255, 90, 70, 60),
    # profondi
    "Blu notte": (0, 10, 120, 0), "Petrolio": (0, 90, 100, 0), "Viola scuro": (70, 0, 140, 0),
    "Vino": (150, 0, 25, 0), "Verde bosco": (0, 120, 30, 0), "Bordeaux": (120, 0, 50, 0),
    # bianchi
    "Bianco caldo": (255, 160, 70, 255), "Bianco": (255, 255, 255, 255), "Bianco freddo": (190, 210, 255, 60),
    "Champagne": (255, 200, 130, 200),
    # nomi della prima versione (momenti)
    "Candela": (255, 70, 5, 255), "Miele": (220, 120, 0, 255),
}
# --------------------------------------------------------------------------- stili x livelli x tavolozze
# Ogni stile ha 4 TAVOLOZZE di colori (0-1 luminose: musica allegra/vivace; 2-3 intense: tenera, triste, cupa;
# in AUTO a ogni brano nuovo si passa all'altra tavolozza dello stesso carattere) e 3 LIVELLI di energia.
# Il livello sceglie il movimento e i gobo; i giochi di colore li sceglie il motore (giochi.py) secondo stile e livello.
LIVELLI = ("calmo", "medio", "pieno")
NTAV = 4


def _lv(nome, *_, look=None, **__):
    return dict(nome=nome, look=look or {})


STILI = [
    dict(key="ATTESA", caption="Attesa", hint="silenzio, musica ferma", ui=(120, 130, 170), keych="1",
         tavolozze=[("Alba", ["Pesca", "Rosa cipria", "Lavanda"]), ("Laguna", ["Turchese", "Celeste", "Menta chiara"]),
                    ("Notte", ["Blu notte", "Indaco", "Viola scuro"]), ("Brace", ["Ambra", "Cremisi", "Vino"])],
         livelli=[_lv("Respiro", "lento", 5000, 1500, beat=False, dim=0.6),
                  _lv("Onda", "lento", 7000, 2500, beat=False, dim=0.55),
                  _lv("Quiete", "lento", 9000, 4000, beat=False, dim=0.45)]),
    dict(key="CLASSICA", caption="Classica", hint="orchestra, pianoforte, colonne sonore", ui=(214, 190, 140),
         keych="2",
         tavolozze=[("Luce d'oro", ["Bianco caldo", "Oro", "Champagne", "Pesca"]),
                    ("Cielo", ["Bianco freddo", "Celeste", "Azzurro", "Lavanda"]),
                    ("Notturno", ["Blu notte", "Indaco", "Ametista", "Petrolio"]),
                    ("Dramma", ["Cremisi", "Vino", "Oro", "Porpora"])],
         livelli=[_lv("Pianissimo", "lento", 10000, 8000, beat=False, dim=0.7),
                  _lv("Cantabile", "scorre", 7000, 5000, beat=False),
                  _lv("Tutti", "pieno", 3500, 3500, beat=False)]),
    dict(key="LENTO", caption="Lento", hint="ballata, slow, brano tenero", ui=(240, 120, 170), keych="3",
         tavolozze=[("Romantico", ["Rosa", "Rosa cipria", "Pesca", "Lavanda"]),
                    ("Sogno", ["Lavanda", "Celeste", "Lilla", "Menta chiara"]),
                    ("Chiaro di luna", ["Indaco", "Azzurro", "Bianco freddo", "Viola"]),
                    ("Passione", ["Cremisi", "Rosa shocking", "Porpora", "Rosso"])],
         livelli=[_lv("Sussurro", "lento", 2500), _lv("Abbraccio", "scorre", 2000), _lv("Cuore", "scorre", 1500)]),
    dict(key="ACUSTICO", caption="Acustico", hint="jazz, swing, folk, liscio", ui=(240, 170, 40), keych="4",
         tavolozze=[("Sole", ["Giallo", "Oro", "Arancio", "Bianco caldo"]),
                    ("Bosco", ["Verde", "Smeraldo", "Oro", "Lime"]),
                    ("Jazz club", ["Blu cobalto", "Ambra", "Porpora", "Petrolio"]),
                    ("Tango", ["Rosso", "Vino", "Oro", "Magenta"])],
         livelli=[_lv("Lume", "lento", 1500), _lv("Swing", "scorre", 800), _lv("Festa", "alterna", 400)]),
    dict(key="POP", caption="Pop", hint="pop, soul, funk, italiana", ui=(255, 60, 170), keych="5",
         tavolozze=[("Caramelle", ["Fucsia", "Ciano", "Giallo", "Lime"]),
                    ("Tropicale", ["Turchese", "Arancio", "Rosa shocking", "Verde"]),
                    ("Synth", ["Viola", "Ciano", "Magenta", "Blu"]),
                    ("Fuoco", ["Rosso", "Arancio", "Magenta", "Oro"])],
         livelli=[_lv("Strofa", "scorre", 1200, dim=0.75), _lv("Ritornello", "alterna", 300),
                  _lv("Tutti su", "pieno", 150, look=dict(prism=True, prism_rot="fast"))]),
    dict(key="ROCK", caption="Rock", hint="chitarre, batteria, energia", ui=(230, 40, 30), keych="6",
         tavolozze=[("Incendio", ["Rosso", "Arancio", "Giallo", "Bianco"]),
                    ("Acciaio", ["Bianco freddo", "Ciano", "Blu", "Bianco"]),
                    ("Metal", ["Rosso", "Viola", "Blu", "Bianco freddo"]),
                    ("Veleno", ["Verde", "Lime", "Viola", "Bianco"])],
         livelli=[_lv("Brace", "lento", 900), _lv("Riff", "unito", 120), _lv("Assolo", "caso", 60, out=600)]),
    dict(key="URBAN", caption="Urban", hint="hip hop, R&B, reggaeton, latino", ui=(150, 50, 255), keych="7",
         tavolozze=[("Miami", ["Rosa shocking", "Turchese", "Viola", "Oro"]),
                    ("Oro e porpora", ["Oro", "Porpora", "Magenta", "Ambra"]),
                    ("Club", ["UV", "Fucsia", "Blu", "Ciano"]),
                    ("Notte rossa", ["Rosso", "Cremisi", "Viola", "UV"])],
         livelli=[_lv("Lounge", "lento", 1200), _lv("Groove", "scorre", 250),
                  _lv("Club", "alterna", 100, look=dict(prism=True, prism_rot="fast"))]),
    dict(key="DANCE", caption="Dance", hint="house, techno, EDM, disco", ui=(0, 200, 255), keych="8",
         tavolozze=[("Neon", ["Ciano", "Magenta", "Lime", "Blu"]),
                    ("Arcobaleno", ["Rosso", "Arancio", "Giallo", "Verde", "Ciano", "Blu", "Viola", "Magenta"]),
                    ("Laser", ["Verde", "UV", "Ciano", "Bianco freddo"]),
                    ("Inferno", ["Rosso", "Fucsia", "Arancio", "Bianco"])],
         livelli=[_lv("Break", "lento", 1500), _lv("Groove", "alterna", 150),
                  _lv("Drop", "pieno", 40, look=dict(prism=True, prism_rot="fast"))]),
]


# Movimento delle teste (EFX) per stile e livello. ax/ay = ampiezza in frazione dei limiti (0-1), ms = un giro;
# stile: "insieme", "specchio" (teste dispari al contrario), "onda" (sfasate lungo la fila), "caos" (sfasamenti casuali)
MOVES = {
    "ATTESA":   [dict(alg="Circle", ax=0.15, ay=0.15, ms=24000, stile="onda")] * 3,
    "CLASSICA": [dict(alg="Eight", ax=0.30, ay=0.25, ms=20000, stile="specchio"),
                 dict(alg="Circle", ax=0.50, ay=0.40, ms=14000, stile="onda"),
                 dict(alg="Eight", ax=0.80, ay=0.60, ms=8000, stile="specchio")],
    "LENTO":    [dict(alg="Line", ax=0.50, ay=0.10, ms=16000, stile="specchio"),
                 dict(alg="Eight", ax=0.50, ay=0.35, ms=12000, stile="specchio"),
                 dict(alg="Circle", ax=0.70, ay=0.50, ms=8000, stile="onda")],
    "ACUSTICO": [dict(alg="Circle", ax=0.30, ay=0.25, ms=12000, stile="onda"),
                 dict(alg="Eight", ax=0.55, ay=0.40, ms=6000, stile="specchio"),
                 dict(alg="Circle", ax=0.75, ay=0.55, ms=4000, stile="onda")],
    "POP":      [dict(alg="Circle", ax=0.40, ay=0.30, ms=8000, stile="onda"),
                 dict(alg="Eight", ax=0.70, ay=0.55, ms=4000, stile="specchio"),
                 dict(alg="Circle", ax=0.90, ay=0.70, ms=2500, stile="onda")],
    "ROCK":     [dict(alg="Line", ax=0.40, ay=0.10, ms=6000, stile="specchio"),
                 dict(alg="Diamond", ax=0.70, ay=0.60, ms=2500, stile="specchio"),
                 dict(alg="Diamond", ax=1.00, ay=0.90, ms=1200, stile="caos")],
    "URBAN":    [dict(alg="Eight", ax=0.40, ay=0.25, ms=9000, stile="specchio"),
                 dict(alg="Line", ax=0.80, ay=0.15, ms=3000, stile="specchio"),
                 dict(alg="Eight", ax=0.90, ay=0.70, ms=2000, stile="onda")],
    "DANCE":    [dict(alg="Circle", ax=0.30, ay=0.30, ms=10000, stile="onda"),
                 dict(alg="Circle", ax=0.80, ay=0.60, ms=2000, stile="onda"),
                 dict(alg="Lissajous", ax=1.00, ay=0.90, ms=1600, stile="caos", xf=3, yf=2)],
}
# Gobo e prismi per stile (solo sui fari che li hanno; vedi qxf.look_values). Un gobo numerico cambia col livello.
LOOKS = {
    "ATTESA":   dict(gobo="open"),
    "CLASSICA": dict(gobo=1, rot="slow"),
    "LENTO":    dict(gobo="open"),
    "ACUSTICO": dict(gobo=3, rot="slow"),
    "POP":      dict(gobo=2, rot="slow"),
    "ROCK":     dict(gobo="shake_fast"),
    "URBAN":    dict(gobo=4, rot="slow", prism=True, prism_rot="slow"),
    "DANCE":    dict(gobo=5, rot="fast", prism=True, prism_rot="fast"),
}
OPEN_LOOK = dict(gobo="open", prism=False)

# Momenti della serata (scelta manuale; nello stesso SoloFrame degli stili). Sipario = spegne tutto in 8 s.
MOMENTI = [
    dict(nome="Benvenuto", hint="caldo, accogliente", ui=(255, 190, 120), key="Z",
         seq=[("Champagne", 210), ("Rosa cipria", 200), ("Celeste", 180)], fade=4000, hold=6000,
         move=dict(MOVES["ATTESA"][0], ax=0.25, ay=0.2)),
    dict(nome="Pausa", hint="luce bassa", ui=(90, 100, 150), key="X",
         seq=[("Lavanda", 90), ("Celeste", 80)], fade=5000, hold=20000),
    dict(nome="Discorso", hint="bianco fermo", ui=(250, 245, 235), key="C",
         seq=["Bianco caldo"], fade=1500, hold=60000),
    dict(nome="Applauso", hint="luce piena che pulsa", ui=(255, 210, 60), key="V",
         seq=["Oro", "Bianco", "Rosa shocking", "Ciano"], fade=400, hold=400,
         move=dict(alg="Circle", ax=0.8, ay=0.5, ms=3000, stile="onda")),
    dict(nome="Gran finale", hint="tutti i colori, veloce", ui=(255, 80, 200), key="N",
         seq=["Rosso", "Giallo", "Bianco", "Magenta", "Ciano", "Verde", "Bianco", "Blu"], fade=80, hold=250,
         move=dict(alg="Circle", ax=1.0, ay=0.8, ms=1500, stile="caos")),
    dict(nome="Sipario", hint="spegne tutto in 8 s", ui=(70, 40, 60), key="M", stopall=8000),
]

# Colori fissi: due pagine da 12 (nella pagina web tutti insieme). Tasti solo per i primi 12.
FISSI = [("Rosso", "T"), ("Arancio", "Q"), ("Oro", "R"), ("Giallo", "W"), ("Lime", "E"), ("Verde", "F"),
         ("Turchese", "P"), ("Ciano", "O"), ("Blu", "I"), ("Viola", "U"), ("Magenta", "Y"), ("Bianco caldo", "G"),
         ("Vermiglio", None), ("Ambra", None), ("Smeraldo", None), ("Acquamarina", None), ("Azzurro", None),
         ("Indaco", None), ("Porpora", None), ("Fucsia", None), ("Rosa cipria", None), ("Lavanda", None),
         ("Pesca", None), ("Bianco freddo", None)]


def ui_rgb(nome):
    """Colore del pulsante per un colore di PAL (l'ambra/bianco schiarisce verso il bianco caldo)."""
    r, g, b, a = PAL[nome]
    k = a / 255 * 0.6
    return tuple(int(min(255, x + (y - x) * k)) for x, y in zip((r, g, b), (255, 210, 160)))


NO_FADE = ("colour", "shutter", "gobo", "prism", "effect", "speed", "maintenance", "other", "beam")
SWITCH_FX = 1000  # ID della fixture "interruttori" (Generic, universo 4, nessuna uscita)


def argb(rgb):
    r, g, b = rgb
    return str((0xFF << 24) | (r << 16) | (g << 8) | b)


def fg_for(rgb):
    r, g, b = rgb
    return argb((0, 0, 0)) if (0.299 * r + 0.587 * g + 0.114 * b) > 140 else argb((255, 255, 255))


def shade(rgb, k):
    return tuple(int(max(0, min(255, c * k))) for c in rgb)


def load_rig(path=None):
    path = path or paths.RIG_FILE
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- posizione: come la vede il pubblico
def limits(f):
    """Limiti di movimento in % come li vede il pubblico: (pan_min, pan_max, tilt_min, tilt_max).
    Vecchio formato (pan/tilt = centro): ±15 attorno al centro."""
    pc, tc = f.get("pan", 50), f.get("tilt", 50)
    l = [f.get("pan_min", pc - 15), f.get("pan_max", pc + 15), f.get("tilt_min", tc - 15), f.get("tilt_max", tc + 15)]
    l = [max(0, min(100, float(x))) for x in l]
    if l[0] > l[1]:
        l[0], l[1] = l[1], l[0]
    if l[2] > l[3]:
        l[2], l[3] = l[3], l[2]
    return tuple(l)


def inversion(f):
    """(inverti pan, inverti tilt) effettivi: un faro appeso a testa in giù ha pan e tilt al contrario;
    le caselle "inverti" del configuratore correggono ulteriormente (montaggi particolari)."""
    hung = bool(f.get("appeso"))
    return hung != bool(f.get("inverti_pan")), hung != bool(f.get("inverti_tilt"))


def to_dmx(f, pan, tilt):
    """Posizione vista dal pubblico (%) -> % da mandare al faro."""
    ip, it = inversion(f)
    return (100 - pan if ip else pan), (100 - tilt if it else tilt)


def from_dmx(f, pan, tilt):
    """Inverso di to_dmx (valori 0-1)."""
    ip, it = inversion(f)
    return (1 - pan if ip else pan), (1 - tilt if it else tilt)


def dmx_limits(f):
    pm, px, tm, tx = limits(f)
    a, b = to_dmx(f, pm, tm)
    c, d = to_dmx(f, px, tx)
    return (min(a, c), max(a, c), min(b, d), max(b, d))


def check_rig(rig):
    """Profili dei fari + controlli (fixture esistente, modo, sovrapposizioni). Solleva ValueError in italiano."""
    fari = rig.get("fari", [])
    if not fari:
        raise ValueError("Nessun faro nella fila.")
    profs, used = [], {}
    for n, f in enumerate(fari):
        path = qxf.find(f["produttore"], f["modello"])
        if not path:
            raise ValueError(f"{f.get('nome') or n + 1}: fixture {f['produttore']} / {f['modello']} non trovata nella libreria di QLC+.")
        try:
            p = qxf.profile(path, f["modo"])
        except KeyError as ex:
            raise ValueError(f"{f.get('nome') or n + 1}: {ex}") from None
        a = int(f["indirizzo"])
        if a < 1 or a + p["channels"] - 1 > 512:
            raise ValueError(f"{f.get('nome') or n + 1}: indirizzo {a} fuori dall'universo (canali {a}–{a + p['channels'] - 1}).")
        for ch in range(a, a + p["channels"]):
            if ch in used:
                raise ValueError(f"{f.get('nome') or n + 1} e {used[ch]} si sovrappongono sul canale DMX {ch}.")
            used[ch] = f.get("nome") or str(n + 1)
        p["path"] = path
        profs.append(p)
    return profs


# =========================================================================== costruzione
class Builder:
    def __init__(self, rig):
        self.rig = rig
        self.fari = rig["fari"]
        self.profs = check_rig(rig)
        self.functions = []
        self._fid = 0
        self._wid = 0
        self.ids = {"moods": {}, "colors": {}, "momenti": {}}
        self.heads = [i for i, p in enumerate(self.profs) if "pan" in p["roles"] or "tilt" in p["roles"]]
        self.moving = bool(rig.get("movimento", True)) and bool(self.heads)
        self.use_gobo = bool(rig.get("gobo", True))
        random.seed(7)

    # ---- funzioni
    def new_fid(self):
        self._fid += 1
        return self._fid - 1

    def fx_vals(self, i, colour, dim=255, strobe=False, pos=True, look=None, step=0):
        """pos=True: testa al centro dei suoi limiti; pos=False: posizione non scritta (la gestisce l'EFX o resta)."""
        f, p = self.fari[i], self.profs[i]
        pm, px, tm, tx = dmx_limits(f)
        return qxf.scene_values(p, PAL[colour] if isinstance(colour, str) else colour, dim,
                                pan=(pm + px) / 2 if pos else None, tilt=(tm + tx) / 2 if pos else None,
                                strobe=strobe, look=look, step=step)

    def scene(self, name, per_fixture, path, fade_in=0, fade_out=0):
        # MAI Hidden sulle Scene (QLC+ le salverebbe con valori a 0): ordine con le cartelle.
        fid = self.new_fid()
        f = ET.Element("Function", ID=str(fid), Type="Scene", Name=name, Path=path)
        ET.SubElement(f, "Speed", FadeIn=str(fade_in), FadeOut=str(fade_out), Duration="0")
        for fx, v in per_fixture.items():
            if v:
                ET.SubElement(f, "FixtureVal", ID=str(fx)).text = ",".join(f"{i},{x}" for i, x in sorted(v.items()))
        self.functions.append(f)
        return fid

    def chaser(self, name, steps, path, run_order="Loop"):
        fid = self.new_fid()
        f = ET.Element("Function", ID=str(fid), Type="Chaser", Name=name, Path=path)
        ET.SubElement(f, "Speed", FadeIn="0", FadeOut="0", Duration="0")
        ET.SubElement(f, "Direction").text = "Forward"
        ET.SubElement(f, "RunOrder").text = run_order
        ET.SubElement(f, "SpeedModes", FadeIn="PerStep", FadeOut="PerStep", Duration="PerStep")
        for n, (sid, fi, hold, fo) in enumerate(steps):
            ET.SubElement(f, "Step", Number=str(n), FadeIn=str(fi), Hold=str(hold), FadeOut=str(fo)).text = str(sid)
        self.functions.append(f)
        return fid

    def collection(self, name, ids, path):
        fid = self.new_fid()
        f = ET.Element("Function", ID=str(fid), Type="Collection", Name=name, Path=path)
        for n, i in enumerate(ids):
            ET.SubElement(f, "Step", Number=str(n)).text = str(i)
        self.functions.append(f)
        return fid

    def program(self, name, v, mv, look, path):
        """Un programma: chaser dei colori + EFX delle teste, se si muovono. -> (funzione, chaser dei colori).
        FadeOut del passo <= FadeIn (niente gonfiamenti HTP): è anche la dissolvenza d'uscita al cambio programma."""
        n = len(self.fari)
        if "steps" in v:
            plan = [[st[i % len(st)] for i in range(n)] for st in v["steps"]]
        elif "random" in v:
            plan = [[random.choice(v["random"]) for _ in range(n)] for _ in range(v["nsteps"])]
        elif v.get("flat"):            # tutti i fari uguali, un passo per colore (es. crescendo)
            plan = [[c] * n for c in v["seq"]]
        else:
            s = v["seq"]
            plan = [[s[(k + i) % len(s)] for i in range(n)] for k in range(len(s))]
        moving = self.moving and mv is not None
        steps = []
        for k, cols in enumerate(plan):
            per = {}
            for i, c in enumerate(cols):
                cname, dim = (c, 255) if isinstance(c, str) else c
                per[i] = self.fx_vals(i, cname, dim, pos=not moving, look=look, step=k)
            sid = self.scene(f"{name} {k + 1}", per, f"{path}/_passi/{name}")
            hold = v["holds"][k] if "holds" in v else v["hold"]
            steps.append((sid, v["fade"], hold, min(v["fade"], v.get("out", 2500))))
        order = "Random" if "random" in v else "Loop"
        if not moving:
            cid = self.chaser(name, steps, path, order)
            return cid, cid
        cid = self.chaser(f"{name} · colori", steps, f"{path}/_passi/{name}", order)
        return self.collection(name, [cid] + self.efx(name, mv, f"{path}/_passi/{name}"), path), cid

    def efx(self, name, mv, path):
        """Un EFX per ogni gruppo di teste con gli stessi limiti: centro = centro dei limiti, ampiezza = frazione dei
        limiti (Width/Height QLC+ = mezza escursione in valori DMX, 0-127), così il movimento non esce mai dai limiti.
        I limiti sono già convertiti per i fari appesi (pan/tilt invertiti)."""
        groups = {}
        for i in self.heads:
            groups.setdefault(dmx_limits(self.fari[i]), []).append(i)
        out = []
        for g, (lim, heads) in enumerate(groups.items()):
            pm, px, tm, tx = lim
            half_x, half_y = (px - pm) * 2.55 / 2, (tx - tm) * 2.55 / 2
            fid = self.new_fid()
            f = ET.Element("Function", ID=str(fid), Type="EFX", Name=f"{name} · movimento {g + 1}", Path=path)
            for k, i in enumerate(heads):
                fx = ET.SubElement(f, "Fixture")
                ET.SubElement(fx, "ID").text = str(i)
                ET.SubElement(fx, "Head").text = "0"
                ET.SubElement(fx, "Mode").text = "0"   # posizione (pan/tilt)
                back = mv["stile"] == "specchio" and k % 2 == 1
                ET.SubElement(fx, "Direction").text = "Backward" if back else "Forward"
                off = {"onda": (k * 360 // max(1, len(heads))) % 360, "caos": random.randint(0, 359)}.get(mv["stile"], 0)
                ET.SubElement(fx, "StartOffset").text = str(off)
            ET.SubElement(f, "PropagationMode").text = "Parallel"
            ET.SubElement(f, "Speed", FadeIn="0", FadeOut="0", Duration=str(mv["ms"]))
            ET.SubElement(f, "Direction").text = "Forward"
            ET.SubElement(f, "RunOrder").text = "Loop"
            ET.SubElement(f, "Algorithm").text = mv["alg"]
            ET.SubElement(f, "Width").text = str(int(min(127, round(mv["ax"] * half_x))))
            ET.SubElement(f, "Height").text = str(int(min(127, round(mv["ay"] * half_y))))
            ET.SubElement(f, "Rotation").text = "0"
            ET.SubElement(f, "StartOffset").text = "0"
            ET.SubElement(f, "IsRelative").text = "0"
            for axis, offset, freq, phase in (("X", (pm + px) / 2, mv.get("xf", 1), 90), ("Y", (tm + tx) / 2, mv.get("yf", 1), 0)):
                a = ET.SubElement(f, "Axis", Name=axis)
                ET.SubElement(a, "Offset").text = str(int(round(offset * 2.55)))
                ET.SubElement(a, "Frequency").text = str(freq)
                ET.SubElement(a, "Phase").text = str(phase)
            self.functions.append(f)
            out.append(fid)
        return out

    def look_scene(self, name, look, path, step=0):
        """Gobo/prismi dello stile (e teste al centro dei limiti se non si muovono): non tocca i colori."""
        per = {}
        for i, (f, p) in enumerate(zip(self.fari, self.profs)):
            v = qxf.look_values(p, look, step) if look else {}
            if not self.moving and ("pan" in p["roles"] or "tilt" in p["roles"]):
                pm, px, tm, tx = dmx_limits(f)
                full = qxf.scene_values(p, (0, 0, 0, 0), 0, pan=(pm + px) / 2, tilt=(tm + tx) / 2)
                for r in ("pan", "tilt", "pan_fine", "tilt_fine"):
                    for ch in p["roles"].get(r, []):
                        v[ch] = full[ch]
            per[i] = v
        return self.scene(name, per, path)

    def build_functions(self):
        """Stili: un programma per stile x livello = movimento (EFX) + gobo/prismi + segnaposto. I COLORI non sono qui:
        li mette il motore dei giochi del ponte accendendo le tessere (scena per faro x colore x intensità x fade)."""
        nsw = len(SWITCHES)
        for si, m in enumerate(STILI):
            m["prog"] = []
            for li, lv in enumerate(m["livelli"]):
                mv = MOVES[m["key"]][li]
                look = dict(LOOKS[m["key"]], **lv.get("look", {}))
                if isinstance(look.get("gobo"), int):
                    look["gobo"] += 2 * li
                if not self.use_gobo:
                    look = OPEN_LOOK
                name = f"{m['caption']} · {lv['nome']}"
                path = f"Musica/Stili/{m['caption']}"
                ids = [self.scene(f"{name} · segnaposto", {SWITCH_FX: {nsw: 10 + si * 3 + li}}, path + "/_passi"),
                       self.look_scene(f"{name} · gobo", look, path + "/_passi")]
                if self.moving:
                    ids += self.efx(name, dict(mv), path + "/_passi")
                m["prog"].append(dict(fid=self.collection(name, ids, path), livello=li, nome=lv["nome"]))
        # tessere: per ogni faro, colore, intensità e dissolvenza una scena (ID consecutivi: il ponte le calcola)
        self.colori_tessere = sorted({c for m in STILI for _, C in m["tavolozze"] for c in C} | {"Bianco"})
        self.tessere_base = self._fid
        for i in range(len(self.fari)):
            for c in self.colori_tessere:
                for d in DIM_TESSERE:
                    for fms in FADE_TESSERE:
                        self.scene(f"{self.fari[i].get('nome') or i + 1} · {c} {round(d / 2.55)}% {fms}ms",
                                   {i: self.fx_vals(i, c, d, pos=False)}, f"Musica/_tessere/Faro {i + 1}", fms, fms)
        self.momenti = []
        for mo in MOMENTI:
            fid = None
            if "stopall" not in mo:
                mv = mo.get("move")
                fid = self.program(mo["nome"], mo, dict(mv, stile=mv.get("stile", "onda")) if mv else None, OPEN_LOOK,
                                   "Musica/Momenti")[0]
            self.momenti.append((mo, fid))
        self.color_buttons = []
        for c, key in FISSI:
            fid = self.scene(c, {i: self.fx_vals(i, c, look=OPEN_LOOK) for i in range(len(self.fari))},
                             "Musica/Colori fissi", 1500, 1500)
            self.color_buttons.append((c, fid, ui_rgb(c), key))
        # interruttori letti dal ponte: ognuno accende un canale della fixture "interruttori" (universo 4, senza uscita)
        self.sw = {k: self.scene(f"Interruttore · {n}", {SWITCH_FX: {j: 255}}, "Musica/Interruttori")
                   for j, (k, n) in enumerate(SWITCHES)}
        # lampo e strobo non toccano posizione, gobo e prismi (le teste continuano il loro movimento)
        self.lampo = self.scene("Lampo", {i: self.fx_vals(i, "Bianco", pos=False) for i in range(len(self.fari))}, "Effetti")
        self.strobo = self.scene("Strobo", {i: self.fx_vals(i, (255, 230, 200, 255), strobe=True, pos=False)
                                            for i in range(len(self.fari))}, "Effetti")

    def wid(self):
        self._wid += 1
        return str(self._wid)


FADE_TESSERE = (0, 180, 700, 2200)     # = giochi.FADE_MS
DIM_TESSERE = (255, 70)                 # piena, bassa
SWITCHES = (("auto", "Auto stile"), ("luce", "Luce segue la musica"), ("battito", "Colori sul battito"),
            ("lampi", "Lampi e drop"))
FONT_BTN = "Arial,13,-1,5,75,0,0,0,0,0"
FONT_MOOD = "Arial,11,-1,5,75,0,0,0,0,0"
FONT_BIG = "Arial,16,-1,5,75,0,0,0,0,0"
FONT_TITLE = "Arial,15,-1,5,75,0,0,0,0,0"
FONT_SMALL = "Arial,11,-1,5,50,0,0,0,0,0"
BG_PANEL = argb((30, 34, 48))       # Risonanza: grafite / blu notte (i colori li mettono i pulsanti)
BG_ROOT = argb((15, 17, 24))
TXT_LIGHT = argb((232, 236, 244))


def appearance(parent, bg="Default", fg="Default", font="Default", style="None"):
    a = ET.SubElement(parent, "Appearance")
    ET.SubElement(a, "FrameStyle").text = style
    ET.SubElement(a, "ForegroundColor").text = fg
    ET.SubElement(a, "BackgroundColor").text = bg
    ET.SubElement(a, "BackgroundImage").text = "None"
    ET.SubElement(a, "Font").text = font


def winstate(parent, x, y, w, h):
    ET.SubElement(parent, "WindowState", Visible="True", X=str(x), Y=str(y), Width=str(w), Height=str(h))


def build_vc(B):
    def frame(parent, caption, x, y, w, h, solo=False, header=True, bg=BG_PANEL, collapsed=False, pagine=None):
        f = ET.SubElement(parent, "SoloFrame" if solo else "Frame", Caption=caption, ID=B.wid())
        appearance(f, bg=bg, fg=TXT_LIGHT, font=FONT_TITLE, style="Sunken" if header else "None")
        winstate(f, x, y, w, h)
        ET.SubElement(f, "AllowChildren").text = "True"
        ET.SubElement(f, "AllowResize").text = "True"
        ET.SubElement(f, "ShowHeader").text = "True" if header else "False"
        ET.SubElement(f, "ShowEnableButton").text = "False"
        if solo:
            ET.SubElement(f, "Mixing").text = "False"
            ET.SubElement(f, "ExcludeMonitored").text = "True"
        ET.SubElement(f, "Collapsed").text = "True" if collapsed else "False"
        ET.SubElement(f, "Disabled").text = "False"
        if pagine:
            ET.SubElement(f, "Multipage", PagesNum=str(len(pagine)), CurrentPage="0")
            for i, n in enumerate(pagine):
                ET.SubElement(f, "Shortcut", Page=str(i), Name=n)
            ET.SubElement(f, "PagesLoop").text = "True"
        return f

    def button(parent, caption, x, y, w, h, fid=None, action="Toggle", key=None, rgb=(80, 80, 80), stop_fade=None,
               font=None, page=None):
        b = ET.SubElement(parent, "Button", Caption=caption, ID=B.wid(), Icon="")
        if page:
            b.set("Page", str(page))
        winstate(b, x, y, w, h)
        appearance(b, bg=argb(rgb), fg=fg_for(rgb), font=font or FONT_BTN)
        ET.SubElement(b, "Function", ID=str(fid if fid is not None else 4294967295))
        a = ET.SubElement(b, "Action")
        if action == "Flash":  # Override: vince sul programma in corso (lampo, strobo)
            a.set("Override", "1"); a.set("ForceLTP", "0")
        if action == "StopAll" and stop_fade:
            a.set("FadeOut", str(stop_fade))
        a.text = action
        if key:
            ET.SubElement(b, "Key").text = key
        ET.SubElement(b, "Intensity", Adjust="False").text = "100"
        return b

    def label(parent, caption, x, y, w, h):
        l = ET.SubElement(parent, "Label", Caption=caption, ID=B.wid())
        winstate(l, x, y, w, h)
        appearance(l, fg=TXT_LIGHT, font=FONT_SMALL)

    def slider(parent, caption, x, y, w, h, mode="Level", value=255, channels=(), style="Slider"):
        """Level senza canali = impostazione letta dal ponte; Submaster = scala le funzioni del suo frame."""
        s = ET.SubElement(parent, "Slider", Caption=caption, ID=B.wid(), WidgetStyle=style, InvertedAppearance="false")
        winstate(s, x, y, w, h)
        appearance(s, bg=BG_PANEL, fg=TXT_LIGHT, font=FONT_BTN, style="Sunken")
        ET.SubElement(s, "SliderMode", ValueDisplayStyle="Percentage", ClickAndGoType="None", Monitor="false").text = mode
        lv = ET.SubElement(s, "Level", LowLimit="0", HighLimit="255", Value=str(value))
        for fx, ch in channels:
            ET.SubElement(lv, "Channel", Fixture=str(fx)).text = str(ch)
        pb = ET.SubElement(s, "Playback")
        ET.SubElement(pb, "Function").text = "4294967295"
        return s

    vc = ET.Element("VirtualConsole")
    root = ET.SubElement(vc, "Frame", Caption="")
    appearance(root, bg=BG_ROOT)
    ids = B.ids
    meta = {"moods": [], "colori": [], "momenti": []}

    # un programma alla volta: stili (3 livelli x 2 tavolozze), colori fissi e momenti nello stesso SoloFrame,
    # con il submaster DINAMICA che li scala (lo muove la musica)
    prog = frame(root, "", 0, 0, 780, 700, solo=True, header=False, bg=BG_ROOT)
    fa = frame(prog, "STILI  ·  calmo / medio / pieno  ·  i colori li fa il motore dei giochi",
               10, 10, 760, 520)
    for i, m in enumerate(STILI):
        cx, cy = i % 2, i // 2
        wids = []
        for li, pr in enumerate(m["prog"]):
            key = m["keych"] if li == 1 else None
            cap = f"{m['caption']}{f'  [{key}]' if key else ''}\n{pr['nome']}"
            rgb = shade(m["ui"], (0.5, 0.75, 1.0)[li])
            b = button(fa, cap, 10 + cx * 374 + li * 121, 40 + cy * 119, 118, 113, pr["fid"], key=key, rgb=rgb,
                       font=FONT_MOOD)
            wids.append(int(b.get("ID")))
        ids["moods"][m["key"]] = wids
        meta["moods"].append(dict(key=m["key"], caption=m["caption"], hint=m["hint"], ui=m["ui"], keych=m["keych"],
                                  varianti=[p["nome"] for p in m["prog"]], livelli=[0, 1, 2],
                                  nomi_tavolozze=[t[0] for t in m["tavolozze"]],
                                  tavolozze=[t[1] for t in m["tavolozze"]],
                                  colori_tavolozze=[[ui_rgb(c) for c in t[1]] for t in m["tavolozze"]]))
    ids["tessere"] = dict(base=B.tessere_base, colori=B.colori_tessere, dim=list(DIM_TESSERE),
                          fade=list(FADE_TESSERE), fari=len(B.fari))
    ids["fari"] = [dict(appeso=bool(f.get("appeso"))) for f in B.fari]
    fc = frame(prog, "COLORI FISSI", 10, 538, 410, 152, pagine=["Colori 1", "Colori 2"])
    for i, (cap, fid, ui, key) in enumerate(B.color_buttons):
        j = i % 12
        b = button(fc, f"{cap}\n[{key}]" if key else cap, 6 + (j % 6) * 67, 34 + (j // 6) * 58, 64, 54, fid, key=key,
                   rgb=ui, font=FONT_MOOD, page=i // 12)
        ids["colors"][cap] = int(b.get("ID"))
        meta["colori"].append(dict(nome=cap, ui=ui, key=key or ""))
    fm = frame(prog, "MOMENTI", 428, 538, 342, 152)
    for i, (mo, fid) in enumerate(B.momenti):
        kw = dict(action="StopAll", stop_fade=mo["stopall"]) if "stopall" in mo else {}
        b = button(fm, f"{mo['nome']}\n[{mo['key']}]", 6 + (i % 3) * 112, 34 + (i // 3) * 58, 108, 54, fid, key=mo["key"],
                   rgb=mo["ui"], font=FONT_MOOD, **kw)
        ids["momenti"][mo["nome"]] = int(b.get("ID"))
        meta["momenti"].append(dict(nome=mo["nome"], hint=mo["hint"], ui=mo["ui"], key=mo["key"]))
    fp = frame(root, "LA MUSICA", 790, 10, 270, 680)
    ids["auto"] = int(button(fp, "AUTO STILE  [A]\nla musica sceglie", 10, 40, 250, 90, B.sw["auto"], key="A",
                             rgb=(0, 190, 240), font=FONT_BIG).get("ID"))
    ids["luce"] = int(button(fp, "LUCE SEGUE LA MUSICA  [S]\nenergia e cassa", 10, 136, 250, 64,
                             B.sw["luce"], key="S", rgb=(40, 120, 220)).get("ID"))
    ids["battito"] = int(button(fp, "COLORI SUL BATTITO  [D]\naltrimenti a tempo libero", 10, 206, 250, 64,
                                B.sw["battito"], key="D", rgb=(120, 70, 230)).get("ID"))
    ids["lampi"] = int(button(fp, "LAMPI E DROP  [H]\naccenti forti e drop", 10, 276, 250, 64,
                              B.sw["lampi"], key="H", rgb=(220, 40, 150)).get("ID"))
    ids["sensibilita"] = int(slider(fp, "SENSIBILITÀ", 10, 348, 250, 200, value=128, style="Knob").get("ID"))
    label(fp, "I colori e i giochi li decide Risonanza\n(pagina http://localhost:8090, fari in\n/config) "
              "e la luce segue la musica col\ngran master. Se scegli tu uno stile,\nAUTO si spegne: riaccendilo con [A].",
          10, 556, 250, 110)
    clk = ET.SubElement(root, "Clock", Type="Clock", ID=B.wid())
    winstate(clk, 1070, 10, 200, 60)
    appearance(clk, bg=BG_PANEL, fg=TXT_LIGHT, font="Arial,22,-1,5,75,0,0,0,0,0", style="Sunken")
    ids["luminosita"] = int(slider(root, "LUMINOSITÀ", 1070, 80, 98, 260).get("ID"))
    # dimmer dei fari RGB: le loro scene non scrivono il master dimmer, lo tiene aperto questo slider
    dims = [(i, ch) for i, p in enumerate(B.profs) if p["kind"] == "rgb" for ch in p["roles"].get("dimmer", [])]
    if dims:
        ids["dimmer"] = int(slider(root, "DIMMER RGB", 1172, 80, 98, 260, channels=dims).get("ID"))
    fe = frame(root, "EFFETTI", 1070, 350, 200, 340)
    ids["lampo"] = int(button(fe, "LAMPO\n(tieni premuto)  [J]", 10, 40, 180, 70, B.lampo, action="Flash", key="J",
                              rgb=(250, 240, 220)).get("ID"))
    ids["strobo"] = int(button(fe, "STROBO\n(tieni premuto)  [K]", 10, 115, 180, 70, B.strobo, action="Flash", key="K",
                               rgb=(225, 222, 215)).get("ID"))
    ids["blackout"] = int(button(fe, "BLACKOUT  [B]", 10, 190, 180, 65, action="Blackout", key="B", rgb=(70, 70, 76)).get("ID"))
    ids["stop"] = int(button(fe, "STOP TUTTO\nsfuma 3 s  [0]", 10, 260, 180, 70, action="StopAll", key="0",
                             rgb=(120, 20, 20), stop_fade=3000).get("ID"))
    ids["meta"] = meta

    props = ET.SubElement(vc, "Properties")
    ET.SubElement(props, "Size", Width="1280", Height="700")
    ET.SubElement(props, "GrandMaster", ChannelMode="Intensity", ValueMode="Reduce", SliderMode="Normal")
    return vc


def build(rig=None, out=None, ids_path=None, fixture_dir=None):
    """Genera workspace e vc_ids.json (e copia le fixture usate in fixture_dir). Restituisce il testo XML."""
    rig = rig or load_rig()
    out, ids_path = out or paths.QXW_FILE, ids_path or paths.IDS_FILE
    B = Builder(rig)
    B.build_functions()
    ws = ET.Element("Workspace", xmlns="http://www.qlcplus.org/Workspace", CurrentWindow="VirtualConsole")
    cr = ET.SubElement(ws, "Creator")
    ET.SubElement(cr, "Name").text = "Q Light Controller Plus"
    ET.SubElement(cr, "Version").text = "4.14.4"
    ET.SubElement(cr, "Author").text = "Risonanza"
    eng = ET.SubElement(ws, "Engine")
    iom = ET.SubElement(eng, "InputOutputMap")
    usc = rig.get("uscita", {"plugin": "DMX USB", "linea": 0})
    for u in range(4):
        uni = ET.SubElement(iom, "Universe", Name=f"Universe {u + 1}" if u < 3 else "Interruttori (nessuna uscita)", ID=str(u))
        if u == 0 and usc.get("plugin"):
            ET.SubElement(uni, "Output", Plugin=usc["plugin"], Line=str(usc.get("linea", 0)))
    for i, (f, p) in enumerate(zip(B.fari, B.profs)):
        fx = ET.SubElement(eng, "Fixture")
        for tag, val in (("Manufacturer", p["manufacturer"]), ("Model", p["model"]), ("Mode", p["mode"]),
                         ("ID", i), ("Name", f.get("nome") or f"Faro {i + 1}"), ("Universe", 0),
                         ("Address", int(f["indirizzo"]) - 1), ("Channels", p["channels"])):
            ET.SubElement(fx, tag).text = str(val)
        # ruota/macro colore, shutter, gobo, effetti: devono SCATTARE, non sfumare (una ruota che sfuma da un
        # colore all'altro attraversa gli altri colori, uno shutter attraversa la zona strobo)
        snap = sorted(i for r in NO_FADE for i in p["roles"].get(r, []))
        if snap:
            ET.SubElement(fx, "ExcludeFade").text = ",".join(map(str, snap))
    fx = ET.SubElement(eng, "Fixture")
    nsw = len(SWITCHES) + 1        # + un canale "stile acceso" scritto dai segnaposto dei programmi
    for tag, val in (("Manufacturer", "Generic"), ("Model", "Generic"), ("Mode", f"{nsw} Channel"), ("ID", SWITCH_FX),
                     ("Name", "Interruttori del ponte"), ("Universe", 3), ("Address", 0), ("Channels", nsw)):
        ET.SubElement(fx, tag).text = str(val)
    g = ET.SubElement(eng, "FixtureGroup", ID="0")
    ET.SubElement(g, "Name").text = "Fila di fari"
    ET.SubElement(g, "Size", X=str(len(B.fari)), Y="1")
    for i in range(len(B.fari)):
        ET.SubElement(g, "Head", X=str(i), Y="0", Fixture=str(i)).text = "0"
    for f in B.functions:
        eng.append(f)
    ws.append(build_vc(B))
    sd = ET.SubElement(ws, "SimpleDesk")
    ET.SubElement(sd, "Engine")
    ET.indent(ws, " ")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE Workspace>\n' + ET.tostring(ws, encoding="unicode") + "\n"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(xml)
    with open(ids_path, "w", encoding="utf-8") as fh:
        json.dump(B.ids, fh, indent=1, ensure_ascii=False)
    # copia delle fixture usate, per portare il progetto su un altro computer
    fixture_dir = fixture_dir or paths.FIXTURE_COPY_DIR
    os.makedirs(fixture_dir, exist_ok=True)
    for p in B.profs:
        dst = os.path.join(fixture_dir, os.path.basename(p["path"]))
        if not os.path.exists(dst):
            with open(p["path"], "rb") as a, open(dst, "wb") as b:
                b.write(a.read())
    print(f"Scritto {out}: {len(B.fari)} fari, {len(B.functions)} funzioni, {B._wid} widget")
    return xml
