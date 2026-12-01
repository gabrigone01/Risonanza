#!/usr/bin/env python3
"""Verifica l'analisi senza scheda audio né QLC+ (molto più veloce del tempo reale).

    python3 Risonanza/scripts/prova_audio.py                    brani sintetici: battito, BPM, silenzio, classica/dance
    python3 Risonanza/scripts/prova_audio.py brano.mp3 ...       file veri: stile nel tempo, BPM, drop, livelli, tavolozza
    python3 Risonanza/scripts/prova_audio.py --giochi            anteprima testuale dei giochi di luce

Con i brani sintetici YAMNet riconosce quasi tutto come "elettronica" (sono suoni di sintesi): per questo la
verifica automatica (anche su GitHub Actions) controlla solo ciò che non dipende dal timbro: BPM entro il 4 %,
silenzio -> ATTESA, classica (senza batteria) -> CLASSICA, dance -> DANCE.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
from risonanza import simulator as S  # noqa: E402

BPM = {"dance": 126, "rock": 140, "urban": 88, "pop": 108, "acustico": 120}
STILE = {"silenzio": "ATTESA", "classica": "CLASSICA", "dance": "DANCE"}


def sintetici(durata):
    from risonanza.analyzer import Analizzatore
    yam = Analizzatore(S.SR).yam
    ok = tot = 0
    for k, s in enumerate(dict.fromkeys(S.TUTTI)):
        r = S.analizza(S.brano(s, durata, 10 + k), an=Analizzatore(S.SR, yamnet=yam or False))
        dom = max(r["mood"], key=r["mood"].get)
        esiti = []
        if s in BPM:
            tot += 1
            b = r["bpm"]
            good = abs(b - BPM[s]) / BPM[s] < 0.04 or abs(b - 2 * BPM[s]) / BPM[s] < 0.08 or abs(2 * b - BPM[s]) / BPM[s] < 0.08
            ok += good
            esiti.append(f"BPM {b:.0f} (atteso {BPM[s]}) {'OK' if good else '??'}")
        if s in STILE:
            tot += 1
            good = dom == STILE[s]
            ok += good
            esiti.append(f"stile {dom} {'OK' if good else '??'}")
        print(f"{s:<9} " + ", ".join(f"{m} {v * 100:.0f}%" for m, v in list(r["mood"].items())[:3]) + "  |  " + "; ".join(esiti))
    print(f"{ok}/{tot} controlli superati")
    return ok == tot


def file_veri(paths):
    for p in paths:
        x = S.leggi_audio(p)
        tl = []

        def cb(t, an, mood, luce, colpi):
            if not tl or tl[-1][1] != mood:
                tl.append((t, mood))
            if an.drop:
                tl.append((t, "DROP"))
        r = S.analizza(x, ogni=cb)
        an = r["an"]
        print(f"\n{os.path.basename(p)}  ({len(x) / S.SR:.0f} s, {r['bpm']:.0f} BPM, colpi {r['colpi']})")
        print("  stili: " + ", ".join(f"{m} {v * 100:.0f}%" for m, v in r["mood"].items()))
        print("  livelli (calmo/medio/pieno): " + " / ".join(f"{r['livelli'].get(k, 0) * 100:.0f}%" for k in range(3)))
        print(f"  tavolozza {an.tavolozza + 1} (carattere {an.carattere:+.2f})")
        print("  " + "  ".join(f"{int(t // 60)}:{int(t % 60):02d} {m}" for t, m in tl))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="*")
    ap.add_argument("-d", "--durata", type=float, default=30.0)
    ap.add_argument("--giochi", action="store_true")
    a = ap.parse_args()
    if a.giochi:
        import runpy
        runpy.run_module("risonanza.giochi", run_name="__main__")
        return
    if a.file:
        file_veri(a.file)
    else:
        sys.exit(0 if sintetici(a.durata) else 1)


if __name__ == "__main__":
    main()
