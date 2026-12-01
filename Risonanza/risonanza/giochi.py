"""Motore dei GIOCHI di luce: decide, passo dopo passo, che colore ha ogni faro della fila.

Mai banale, mai uguale: ci sono più di venti giochi (onde, riempimenti, scintille, solista, incontri al centro,
appesi contro terra, contatori di battuta, ...) e ognuno ha parametri casuali (verso, gruppi, ordine dei colori,
densità, suddivisione del battito, dissolvenza). Il motore ne sceglie uno adatto allo stile e all'energia del
momento e lo cambia a ogni frase musicale (ogni 8-32 battute), a ogni cambio di energia e sui drop, senza ripetere
quelli usati di recente. I colori vengono dalla tavolozza in uso (4 per stile, vedi generator.STILI).

Uscita: per ogni faro (indice colore nella tavolozza | "B" bianco | None spento, intensità 0/1, dissolvenza 0-3);
il ponte la traduce in "tessere" di QLC+ (una scena per faro x colore x intensità x dissolvenza) accese e spente
via Web API. Nessuna dipendenza: si prova a parte con `python3 -m risonanza.giochi`.
"""
import math
import random

# dissolvenze delle tessere (ms) e intensità: devono coincidere con generator.FADE_TESSERE / DIM_TESSERE
FADE_MS = (0, 180, 700, 2200)
PIENA, BASSA = 0, 1

# energia: 0 calmo, 1 medio, 2 pieno. Ogni gioco: (funzione, livelli adatti, peso)
CATALOGO = {}


def gioco(livelli, peso=1.0, nome=None):
    def deco(f):
        CATALOGO[nome or f.__name__] = (f, tuple(livelli), peso)
        return f
    return deco


# --------------------------------------------------------------------------- i giochi
# Firma: f(k, n, nc, p, r) -> lista di n celle (colore, intensità) o None (spento)
#   k passo, n fari, nc colori in tavolozza, p parametri del gioco (scelti a caso all'inizio), r random del gioco.
#   colore: indice nella tavolozza o "B" (bianco). Posizione dei fari: p["ord"] (ordine lungo la fila, già
#   eventualmente invertito) e p["su"] (True = appeso / metà alta).

@gioco((0, 1, 2), 1.2)
def scorre(k, n, nc, p, r):
    """I colori della tavolozza scorrono lungo la fila."""
    return [((p["ord"][i] * p["passo"] + k) % nc, PIENA) for i in range(n)]


@gioco((1, 2), 1.0)
def alterna(k, n, nc, p, r):
    """Pari e dispari si scambiano due colori; ogni giro la coppia cambia."""
    a, b = (k // 2 * 2 + p["off"]) % nc, (k // 2 * 2 + 1 + p["off"]) % nc
    return [((a if (p["ord"][i] + k) % 2 else b), PIENA) for i in range(n)]


@gioco((0, 1, 2), 1.0)
def specchio(k, n, nc, p, r):
    """Onde di colore che partono dal centro (o arrivano al centro)."""
    c = (n - 1) / 2
    return [((int(abs(p["ord"][i] - c)) * p["dir"] + k) % nc, PIENA) for i in range(n)]


@gioco((1, 2), 1.0)
def riempi(k, n, nc, p, r):
    """Un faro alla volta si colora del colore nuovo, finché la fila è piena; poi riparte con il successivo."""
    giro, pos = divmod(k, n)
    return [((giro + (1 if p["ord"][i] <= pos else 0)) % nc, PIENA) for i in range(n)]


@gioco((0, 1), 0.8)
def sfumatura(k, n, nc, p, r):
    """Gradiente della tavolozza lungo la fila che si sposta piano."""
    return [(int((p["ord"][i] / max(1, n - 1)) * (nc - 1) + k) % nc, PIENA) for i in range(n)]


@gioco((0, 1), 0.8)
def respiro(k, n, nc, p, r):
    """Tutta la fila di un colore che respira (piena / bassa), il colore cambia ogni due respiri."""
    return [((k // 4 + p["off"]) % nc, PIENA if k % 2 == 0 else BASSA)] * n


@gioco((1, 2), 1.1)
def scintille(k, n, nc, p, r):
    """Base di un colore a bassa intensità e scintille bianche (o di un altro colore) su fari a caso."""
    base = (k // 8 + p["off"]) % nc
    out = [(base, BASSA)] * n
    for i in r.sample(range(n), max(1, n // p["dens"])):
        out[i] = ("B" if p["bianco"] else (base + 1) % nc, PIENA)
    return out


@gioco((1, 2), 1.0)
def solista(k, n, nc, p, r):
    """Un faro solo acceso forte, gli altri bassi o spenti; il solista salta a caso, mai due volte nello stesso."""
    prev = p.get("_s", -1)
    s = r.choice([i for i in range(n) if i != prev] or [0])
    p["_s"] = s
    col = (k // 4 + p["off"]) % nc
    return [((col, PIENA) if i == s else ((col + 1) % nc, BASSA) if p["fondo"] else None) for i in range(n)]


@gioco((1, 2), 1.0)
def supercar(k, n, nc, p, r):
    """Un punto luminoso che va e viene lungo la fila con una scia."""
    per = max(1, 2 * (n - 1))
    x = k % per
    x = x if x < n else per - x
    col = (k // per + p["off"]) % nc
    out = []
    for i in range(n):
        d = abs(p["ord"][i] - x)
        out.append((col, PIENA) if d == 0 else ((col + 1) % nc, BASSA) if d == 1 and p["scia"] else None)
    return out


@gioco((1, 2), 0.9)
def gruppi(k, n, nc, p, r):
    """La fila divisa in gruppi di 2 o 3 fari, ogni gruppo un colore; i colori ruotano tra i gruppi."""
    return [((p["ord"][i] // p["g"] + k) % nc, PIENA) for i in range(n)]


@gioco((1, 2), 1.0)
def ondata(k, n, nc, p, r):
    """Un colore nuovo spazza la fila da un lato all'altro, poi un altro colore."""
    giro, pos = divmod(k, n + 1)
    return [((giro + (1 if p["ord"][i] < pos else 0)) % nc, PIENA) for i in range(n)]


@gioco((1, 2), 1.0)
def incontro(k, n, nc, p, r):
    """Due colori partono dalle estremità e si incontrano al centro; poi si ricomincia con altri colori."""
    m = (n + 1) // 2
    giro, pos = divmod(k, m + 1)
    a, b = (2 * giro) % nc, (2 * giro + 1) % nc
    out = []
    for i in range(n):
        o = p["ord"][i]
        d = min(o, n - 1 - o)
        out.append(((a if o < n / 2 else b), PIENA) if d < pos else ((giro + 2) % nc, BASSA))
    return out


@gioco((2,), 0.9)
def esplosione(k, n, nc, p, r):
    """Dal centro verso i lati, poi tutta la fila bianca, poi buio: per i momenti più carichi."""
    c = (n - 1) / 2
    fasi = int(c) + 3
    f = k % fasi
    if f == fasi - 2:
        return [("B", PIENA)] * n
    if f == fasi - 1:
        return [None] * n
    col = (k // fasi) % nc
    return [((col, PIENA) if abs(p["ord"][i] - c) <= f else None) for i in range(n)]


@gioco((2,), 1.0)
def scacchiera(k, n, nc, p, r):
    """Fari alterni accesi e spenti (passi di buio): secco, ritmico."""
    col = (k // 2 + p["off"]) % nc
    return [((col, PIENA) if (p["ord"][i] + k) % 2 == 0 else None) for i in range(n)]


@gioco((1, 2), 1.0)
def unisono(k, n, nc, p, r):
    """Tutta la fila dello stesso colore, cambia a ogni passo (colpi di batteria, riff)."""
    return [((k * p["passo"] + p["off"]) % nc, PIENA)] * n


@gioco((2,), 0.8)
def colpo_buio(k, n, nc, p, r):
    """Colore pieno e buio alternati su tutta la fila."""
    return [((k // 2 + p["off"]) % nc, PIENA)] * n if k % 2 == 0 else [None] * n


@gioco((0, 1, 2), 1.0)
def due_mondi(k, n, nc, p, r):
    """Fari appesi contro fari a terra (o metà sinistra contro destra): due colori che si scambiano."""
    a, b = (k // 2 + p["off"]) % nc, (k // 2 + p["off"] + 1 + nc // 2) % nc
    return [((a if p["su"][i] == (k % 2 == 0) else b), PIENA) for i in range(n)]


@gioco((1, 2), 0.9)
def contatore(k, n, nc, p, r):
    """Dentro la battuta i fari accesi crescono: 1, 2, 3, 4 quarti della fila; poi si ricomincia col colore dopo."""
    q = k % 4 + 1
    col = (k // 4 + p["off"]) % nc
    return [((col, PIENA) if p["ord"][i] < math.ceil(n * q / 4) else None) for i in range(n)]


@gioco((1, 2), 0.8)
def casuale(k, n, nc, p, r):
    """Colori a caso per faro e per passo."""
    return [(r.randrange(nc), PIENA) for _ in range(n)]


@gioco((1, 2), 0.9)
def pioggia(k, n, nc, p, r):
    """Gocce: a ogni passo si accendono pochi fari a caso, gli altri si spengono (la dissolvenza fa la scia)."""
    out = [None] * n
    for i in r.sample(range(n), max(1, n // p["dens"])):
        out[i] = (r.randrange(nc), PIENA)
    return out


@gioco((1, 2), 0.9)
def inseguimento(k, n, nc, p, r):
    """Due punti di colori diversi corrono in versi opposti e si incrociano."""
    a, b = k % n, (n - 1 - k) % n
    out = [((k // n + 2) % nc, BASSA) if p["fondo"] else None for _ in range(n)]
    for i in range(n):
        if p["ord"][i] == a:
            out[i] = ((k // n) % nc, PIENA)
        elif p["ord"][i] == b:
            out[i] = ((k // n + 1) % nc, PIENA)
    return out


@gioco((0, 1), 0.9)
def marea(k, n, nc, p, r):
    """Due colori che avanzano e arretrano come la marea (fronte morbido)."""
    per = 2 * n
    x = k % per
    x = x if x <= n else per - x
    return [((p["off"] if p["ord"][i] < x else p["off"] + 1) % nc, PIENA if abs(p["ord"][i] - x) > 1 else BASSA)
            for i in range(n)]


@gioco((0,), 1.0)
def lucciole(k, n, nc, p, r):
    """Calmo: tutto basso, ogni tanto un faro si accende piano di un colore e poi si riabbassa."""
    base = p["off"] % nc
    out = [(base, BASSA)] * n
    if r.random() < 0.7:
        out[r.randrange(n)] = ((base + 1 + r.randrange(max(1, nc - 1))) % nc, PIENA)
    return out


@gioco((0, 1), 0.8)
def coppie(k, n, nc, p, r):
    """Coppie di fari vicini dello stesso colore; le coppie si scambiano i colori a croce."""
    return [(((p["ord"][i] // 2) + (k if (p["ord"][i] // 2) % 2 else -k)) % nc, PIENA) for i in range(n)]


# --------------------------------------------------------------------------- scelta e parametri
def parametri(nome, n, su, r):
    """Parametri casuali di un gioco: verso, ordine, gruppi, densità..."""
    ordine = list(range(n))
    if r.random() < 0.5:
        ordine.reverse()
    if nome in ("casuale", "pioggia") or (nome in ("scorre", "riempi", "ondata") and r.random() < 0.15):
        r.shuffle(ordine)            # ordine mescolato: lo stesso gioco "salta" lungo la fila
    if not any(su) or all(su):       # niente appesi (o tutti): la metà sinistra fa da "sopra"
        su = [ordine[i] < n / 2 for i in range(n)]
    return {"ord": ordine, "su": list(su), "passo": r.choice((1, 1, 2)), "off": r.randrange(8),
            "dir": r.choice((1, -1)), "g": r.choice((2, 3)), "dens": r.choice((2, 3, 4)),
            "bianco": r.random() < 0.6, "fondo": r.random() < 0.6, "scia": r.random() < 0.7}


# quanti battiti per passo, per livello (scelta a caso tra questi); 0.5 = mezzo battito
SUDDIVISIONI = {0: (4, 8, 2), 1: (1, 2, 2, 4), 2: (0.5, 1, 1, 2)}
# dissolvenza (indice in FADE_MS) per livello
DISSOLVENZE = {0: (3, 3, 2), 1: (1, 2, 1), 2: (0, 0, 1)}
# stili calmi: passi lunghi e dissolvenze morbide anche nel ritornello (le luci non devono correre)
SUDDIVISIONI_STILE = {
    "LENTO": {0: (8, 16), 1: (4, 8), 2: (2, 4)},
    "CLASSICA": {0: (8, 16), 1: (4, 8), 2: (4, 8)},
    "POP": {0: (4, 8), 1: (2, 4, 4), 2: (1, 2, 2)},
    "ACUSTICO": {0: (4, 8), 1: (2, 4), 2: (1, 2)},
}
DISSOLVENZE_STILE = {
    "LENTO": {0: (3,), 1: (3, 2), 2: (2, 3)},
    "CLASSICA": {0: (3,), 1: (3,), 2: (2, 3)},
    "POP": {0: (3, 2), 1: (2, 1), 2: (1, 1, 0)},
    "ACUSTICO": {0: (3, 2), 1: (2, 1), 2: (1,)},
}
FRASE_X = {"LENTO": 2, "CLASSICA": 2, "POP": 2}   # i giochi cambiano meno spesso
ENERGIA_MIN_BATTITI = 16  # un cambio di energia cambia gioco solo se quello in corso dura da tanto (4 battute)
CALMI = ("LENTO", "CLASSICA")   # qui l'energia cambia solo passo e dissolvenza, i giochi cambiano a fine frase
# stili che preferiscono certi giochi (peso x2) o li evitano (x0.3)
PREFERITI = {
    "CLASSICA": ("sfumatura", "respiro", "marea", "lucciole", "specchio"),
    "LENTO": ("sfumatura", "respiro", "marea", "lucciole", "due_mondi", "coppie"),
    "ACUSTICO": ("scorre", "gruppi", "due_mondi", "coppie", "riempi"),
    "POP": ("alterna", "ondata", "incontro", "riempi", "scorre", "gruppi"),
    "ROCK": ("unisono", "colpo_buio", "scacchiera", "solista", "esplosione", "supercar"),
    "URBAN": ("scintille", "solista", "inseguimento", "due_mondi", "contatore"),
    "DANCE": ("scintille", "pioggia", "inseguimento", "contatore", "esplosione", "colpo_buio", "ondata"),
}
EVITATI = {"CLASSICA": ("colpo_buio", "scacchiera", "esplosione", "casuale", "pioggia"),
           "LENTO": ("colpo_buio", "scacchiera", "esplosione", "casuale", "pioggia", "unisono")}


class Motore:
    def __init__(self, n, appesi=None, seed=None):
        self.n = max(1, n)
        self.su = list(appesi or [False] * self.n)
        self.r = random.Random(seed)
        self.recenti = []
        self.nome, self.p, self.k = None, None, 0
        self.passo_battiti, self.fade = 1, 1
        self.battiti_gioco = 0
        self.frase = 16
        self.fissato = None          # gioco scelto a mano dalla pagina (None = automatico)
        self.varieta = 16            # cambio di gioco ogni tanti battiti (8, 16, 32)
        self.stato = None            # (stile, livello)
        self.mezzo = False
        self.bpm = 0.0               # tempo letto (le ballate lette a tempo doppio rallentano i passi)

    def scegli(self, stile, livello, motivo=""):
        """Nuovo gioco per stile e livello, diverso dagli ultimi usati."""
        cand = []
        for nome, (f, livs, peso) in CATALOGO.items():
            if livello not in livs:
                continue
            w = peso * (2.0 if nome in PREFERITI.get(stile, ()) else 1.0) * (0.3 if nome in EVITATI.get(stile, ()) else 1.0)
            if nome in self.recenti[-6:]:
                w *= 0.05
            if nome == self.nome:
                w = 0
            cand.append((nome, w))
        if self.fissato in CATALOGO:
            nome = self.fissato
        else:
            tot = sum(w for _, w in cand) or 1
            x, nome = self.r.random() * tot, cand[0][0] if cand else "scorre"
            for nm, w in cand:
                x -= w
                if x <= 0:
                    nome = nm
                    break
        self.nome = nome
        self.recenti = (self.recenti + [nome])[-10:]
        self.p = parametri(nome, self.n, self.su, self.r)
        self.k = 0
        self.battiti_gioco = 0
        self.adatta(stile, livello)
        self.frase = (self.r.choice((self.varieta, self.varieta, self.varieta * 2)) if livello else self.varieta * 2) \
            * FRASE_X.get(stile, 1) * (2 if stile in CALMI and self.bpm > 105 else 1)
        self.motivo = motivo
        return nome

    def adatta(self, stile, livello):
        """Passo e dissolvenza per stile e livello, senza cambiare gioco."""
        sud = SUDDIVISIONI_STILE.get(stile, SUDDIVISIONI)[livello]
        self.passo_battiti = self.r.choice(sud)
        if stile in ("LENTO", "CLASSICA") and self.bpm > 105:
            self.passo_battiti *= 2              # ballata letta a tempo doppio
        self.fade = self.r.choice(DISSOLVENZE_STILE.get(stile, DISSOLVENZE)[livello])
        if self.passo_battiti <= 0.5:
            self.fade = 0
        self.stato = (stile, livello)

    def celle(self, nc):
        f = CATALOGO[self.nome][0]
        out = f(self.k, self.n, max(1, nc), self.p, self.r)
        self.k += 1
        return [(c if c is None else (c[0], c[1], self.fade)) for c in out]

    def battito(self, stile, livello, nc, drop=False):
        """A ogni battito (e mezzo battito): -> nuove celle se è ora di un passo, altrimenti None."""
        if drop or self.nome is None or (self.stato and self.stato[0] != stile):
            self.scegli(stile, livello, "drop" if drop else "stile")
        elif self.stato != (stile, livello):
            if self.battiti_gioco >= ENERGIA_MIN_BATTITI and stile not in CALMI:
                self.scegli(stile, livello, "energia")
            else:
                self.adatta(stile, livello)      # cambio d'energia appena dopo un cambio: solo il passo
        elif self.battiti_gioco >= self.frase:
            self.scegli(stile, livello, "frase")
        self.battiti_gioco += 0.5
        pb = self.passo_battiti
        half = round(self.battiti_gioco * 2)
        if half % max(1, round(pb * 2)) == 0:
            return self.celle(nc)
        return None

    def colpo(self, nc):
        """Un passo fuori dal battito (fill: la luce segue i colpi della batteria)."""
        return self.celle(nc)

    def orologio(self, stile, livello, nc):
        """Senza battito (classica, attesa, battito spento): un passo ogni tanto, a tempo libero."""
        if self.stato != (stile, livello) or self.nome is None:
            self.scegli(stile, livello, "energia")
        elif self.k >= self.frase // 2:
            self.scegli(stile, livello, "frase")
        return self.celle(nc)


def passo_libero_s(livello):
    return (4.0, 1.6, 0.8)[livello]


if __name__ == "__main__":       # prova: stampa qualche passo di ogni gioco su 8 fari
    m = Motore(8, [i % 2 == 0 for i in range(8)], seed=1)
    for nome in CATALOGO:
        m.fissato = nome
        m.scegli("POP", 1)
        righe = []
        for _ in range(6):
            c = m.celle(4)
            righe.append("".join("." if x is None else ("W" if x[0] == "B" else "abcd"[x[0]]).upper()
                                 if x[1] == PIENA else ("w" if x[0] == "B" else "abcd"[x[0]]) for x in c))
        print(f"{nome:<13} " + "  ".join(righe))
    print(len(CATALOGO), "giochi")
