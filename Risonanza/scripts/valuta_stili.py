#!/usr/bin/env python3
"""Misura quanto bene l'analizzatore riconosce lo STILE su brani veri con lo stile atteso.

    Risonanza/build/venv/bin/python Risonanza/scripts/valuta_stili.py            tutti i brani di valuta_brani.json
    ... valuta_stili.py -v                                                     anche voce/strumenti/bassi per brano
    ... valuta_stili.py -k rap                                                 solo i brani col nome che contiene "rap"

Ogni brano: 90 s a partire da 30 s (l'inizio di una canzone spesso è un'intro), analizzato come in tempo reale.
"Giusto" = lo stile più presente nel tratto è tra quelli accettati. L'audio decodificato è tenuto in
build/cache_audio (npy) per rifare la prova in fretta dopo ogni ritocco di analyzer.py.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(QUI, "..")))
from risonanza import simulator as S  # noqa: E402

M = os.path.expanduser("~/Music")
CACHE = os.path.normpath(os.path.join(QUI, "..", "build", "cache_audio"))

# brani con lo stile atteso: file locale (non pubblicato, sono i brani della propria libreria), es.
# [{"file": "Basi/Romagna mia.mp3", "stili": "ACUSTICO"}, {"file": "Perfect.mp3", "stili": "LENTO POP"}]
# "file" è relativo a ~/Music (o assoluto); "stili" = stili accettati, separati da spazi.
ELENCO = os.path.normpath(os.path.join(QUI, "..", "valuta_brani.json"))


def brani():
    if not os.path.exists(ELENCO):
        sys.exit(f"Manca {ELENCO}: elenco dei brani con lo stile atteso (vedi in cima a questo script)")
    with open(ELENCO, encoding="utf-8") as f:
        return [(b["file"], b["stili"]) for b in json.load(f)]



def audio(rel):
    os.makedirs(CACHE, exist_ok=True)
    c = os.path.join(CACHE, f"{abs(hash(rel)) % 10 ** 10}.npy")
    if os.path.exists(c):
        return np.load(c)
    x = S.leggi_audio(os.path.join(M, rel))
    a = min(30 * S.SR, max(0, len(x) - 90 * S.SR))
    x = x[a:a + 90 * S.SR]
    np.save(c, x)
    return x


def uno(item):
    rel, attesi = item
    from risonanza.analyzer import Analizzatore
    an = Analizzatore(S.SR)
    acc, pun = {}, {}

    def cb(t, an_, mood, luce, colpi):
        if t > 10 and int(t / 0.5) != int((t - 0.02) / 0.5):
            for k, v in an_.f.items():
                if isinstance(v, float):
                    acc.setdefault(k, []).append(v)
            for k, v in an_.punteggi.items():
                pun.setdefault(k, []).append(v)
    r = S.analizza(audio(rel), an=an, ogni=cb)
    dom = max(r["mood"], key=r["mood"].get)
    f = {k: float(np.median(v)) for k, v in acc.items()}
    p = {k: float(np.median(v)) for k, v in pun.items()}
    return rel, attesi.split(), dom, r["mood"], r["bpm"], f, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", action="store_true", help="dettagli per brano")
    ap.add_argument("-k", default="", help="solo i brani che contengono questo testo")
    a = ap.parse_args()
    lista = [b for b in brani() if a.k.lower() in b[0].lower() and os.path.exists(os.path.join(M, b[0]))]
    ok = 0
    with ProcessPoolExecutor(6) as ex:
        for rel, attesi, dom, mood, bpm, f, p in ex.map(uno, lista):
            good = dom in attesi
            ok += good
            nome = os.path.basename(rel)[:44]
            stili = ", ".join(f"{m[:4]} {v * 100:.0f}" for m, v in list(mood.items())[:3])
            print(f"{'OK' if good else '--'} {nome:<44} {dom:<9} atteso {'/'.join(attesi):<15} {bpm:4.0f} BPM | {stili}")
            if a.v:
                print("     " + "  ".join(f"{k} {v:.2f}" for k, v in sorted(f.items())
                                         if k not in ("livello_db", "rif_db", "loud", "suono")))
                print("     punteggi (mediana): " + "  ".join(f"{k[:4]} {v:.2f}" for k, v in sorted(p.items(), key=lambda kv: -kv[1])))
    print(f"\n{ok}/{len(lista)} brani riconosciuti")


if __name__ == "__main__":
    main()
