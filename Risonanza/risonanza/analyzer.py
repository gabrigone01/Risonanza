"""Analisi del flusso audio: dai campioni allo STILE musicale, all'ENERGIA del momento, al BATTITO e ai COLPI.

Due velocità, come serve alle luci:
- **subito** (ogni ~10 ms): colpi di cassa (impulso di luce), accenti forti (lampi), livello; i battiti sono previsti e
  inviati in anticipo della latenza d'uscita (i colori cambiano *sul* battito, non dopo).
- **in pochi secondi**: tempo (BPM) e chiarezza del battito; lo STILE lo riconosce YAMNet (rete neurale di Google, in
  yamnet.py) su finestre di 1 s ogni 0,5 s, corretto con il ritmo misurato (batteria sì/no, BPM, bassi);
  il CARATTERE (allegro/vivace o tenero/triste/cupo) sceglie la tavolozza; l'ENERGIA (calmo / medio / pieno) segue la
  canzone in ~1 s e il DROP (cassa che rientra forte dopo un break) è immediato.
- **bassi, voce, strumenti** (per capire il genere oltre ai generi di YAMNet):
  BASSI con una FFT lunga (~5 Hz di risoluzione) ogni 50 ms: quanto pesano sul totale, quanto sub-basso c'è sotto i
  60 Hz (808, cassa e basso elettronici; quasi zero negli strumenti acustici), quante note cambia il basso al secondo
  (1-3 ballate e classica, 5-8 pop/rock, 9-11 dance con basso in levare); VOCE (canto, rap, coro) e STRUMENTI
  (chitarra elettrica/acustica, piano, organo, archi, fiati, fisarmonica, contrabbasso, synth) dalle classi di YAMNet.

Interfaccia come l'Analizzatore di Chiaroscuro (per l'unione futura delle due app):
    an = Analizzatore(sr); an.feed(blocco_mono, t); mood, luce, colpi = an.tick(now)
più: an.livello (0-2), an.tavolozza (0-1 luminose, 2-3 intense), an.battiti [(t, posizione nella battuta)], an.bpm,
an.drop, an.punteggi, an.f (caratteristiche, per la pagina), an.voce / an.strumenti (presenza 0-1) e an.sento()
(descrizione in parole di bassi, voce e strumenti). Dipende da numpy.
Soglie qui sotto; verifica: `python3 Risonanza/scripts/prova_audio.py` (brani sintetici o file).
"""
import math
from collections import deque

import numpy as np

# =========================================================================== parametri
SILENZIO_DB = -50        # sotto questo livello (dBFS, dopo la sensibilità) è silenzio
SILENZIO_S = 3.0         # dopo quanto silenzio si va in ATTESA
FINESTRA_S = 6.0         # finestra per tempo e ritmo
ANTICIPO_S = 0.045       # i battiti escono in anticipo di tanto (latenza QLC+ + DMX)
MEMORIA_STILE_S = 3.0    # costante di tempo con cui si accumulano le probabilità dei generi
STILE_MIN_S = 8.0        # un nuovo stile resta almeno così (salvo silenzio)
STILE_CONFERMA_S = 2.0   # un nuovo stile deve vincere per tanto prima di cambiare
STILE_MARGINE = 1.25     # ... e superare quello in corso di tanto (rapporto dei punteggi)
BREAK_MAX_S = 30.0       # in uno stile ritmato il battito può sparire fino a tanto (break) senza cambiare stile
LIVELLO_CONFERMA_S = 1.2  # cambio di energia (calmo/medio/pieno) dopo tanto; salti di volume e drop: subito
LIVELLO_CONFERMA_POP_S = 0.8    # nel pop strofa e ritornello si alternano spesso: più reattivo
LIVELLO_TENUTA_S = 2.5    # un livello resta almeno tanto, salvo salti di volume e drop (niente sfarfallio)
LIVELLO_FINESTRA_S = 0.6  # volume del momento (75° percentile) su tanto
LIVELLO_OGNI_S = 0.1      # ricalcolo dell'energia
SALTO_DB = 5.0            # un salto di volume così rispetto ai 3 s prima cambia l'energia senza aspettare
LAMPO_PAUSA_S = 0.35     # al massimo un lampo ogni ... secondi
LENTO_BPM = 88           # sotto questo tempo un brano con battito è un LENTO (ballata, slow)

# stile -> (impulso sulla cassa 0-1, rilascio dell'impulso in s, luce minima)
CARATTERE = {
    "ATTESA":   (0.00, 0.5, 0.70),
    "CLASSICA": (0.00, 1.0, 0.30),
    "LENTO":    (0.04, 0.9, 0.40),     # quasi niente pulsazione: respira col volume
    "ACUSTICO": (0.15, 0.40, 0.40),
    "POP":      (0.22, 0.30, 0.40),
    "ROCK":     (0.65, 0.15, 0.25),    # un colpetto di luce su ogni cassa e rullante, scuro tra i colpi
    "URBAN":    (0.50, 0.25, 0.30),
    "DANCE":    (0.60, 0.15, 0.25),
}
STILI = list(CARATTERE)
RITMATI = ("LENTO", "ACUSTICO", "POP", "ROCK", "URBAN", "DANCE")
FORTI = ("ROCK", "URBAN", "DANCE", "POP")    # lampi sugli accenti
# ogni quanti battiti cambia colore, per stile e livello (calmo, medio, pieno); 0 = chaser a tempo (non ritmato)
PASSO_BATTITI = {
    "ATTESA": (0, 0, 0), "CLASSICA": (0, 0, 0),
    "LENTO": (8, 4, 4), "ACUSTICO": (4, 4, 2), "POP": (4, 2, 1), "ROCK": (4, 2, 1),
    "URBAN": (4, 2, 1), "DANCE": (4, 2, 1),
}
# classi di YAMNet (AudioSet) -> stile
GENERI = {
    "DANCE": ["Disco", "Electronic music", "House music", "Techno", "Dubstep", "Drum and bass", "Electronica",
              "Electronic dance music", "Trance music", "Dance music"],
    "URBAN": ["Hip hop music", "Beatboxing", "Rhythm and blues", "Reggae", "Music of Latin America", "Salsa music",
              "Afrobeat"],
    "ROCK": ["Rock music", "Heavy metal", "Punk rock", "Grunge", "Progressive rock", "Rock and roll",
             "Psychedelic rock", "Blues", "Ska"],
    "POP": ["Pop music", "Soul music", "Funk", "Music for children", "Christian music", "Gospel music",
            "Independent music", "Song", "Christmas music", "Country"],
    "ACUSTICO": ["Swing music", "Bluegrass", "Folk music", "Jazz", "Flamenco", "Traditional music",
                 "Middle Eastern music", "Music of Bollywood", "Music of Asia", "Music of Africa"],
    "CLASSICA": ["Classical music", "Opera", "Ambient music", "New-age music", "Background music", "Theme music",
                 "Soundtrack music", "Lullaby", "Video game music", "Wedding music", "A capella"],
}
# VOCE e STRUMENTI riconosciuti da YAMNet -> nome nella pagina, classi, voti agli stili (il piano dipende dalla voce)
VOCE = {
    "canto": ["Singing", "Child singing", "Vocal music", "Humming"],
    "rap": ["Rapping", "Beatboxing"],
    "coro": ["Choir", "A capella", "Chant", "Opera", "Yodeling"],
}
STRUMENTI = {
    "chitarra elettrica": (["Electric guitar", "Tapping (guitar technique)", "Steel guitar, slide guitar"],
                           {"ROCK": 1.0}),
    "chitarra acustica": (["Acoustic guitar", "Strum", "Ukulele"], {"POP": 0.6, "ACUSTICO": 0.4}),
    "piano": (["Piano", "Electric piano", "Keyboard (musical)"], {}),
    "organo": (["Hammond organ", "Organ", "Electronic organ"], {"ROCK": 0.4, "POP": 0.3, "CLASSICA": 0.3}),
    "archi": (["Orchestra", "String section", "Bowed string instrument", "Violin, fiddle", "Cello", "Harp",
               "Timpani"], {"CLASSICA": 1.0}),
    "fiati": (["Brass instrument", "Trumpet", "Trombone", "Saxophone", "Clarinet", "French horn", "Flute"],
              {"ACUSTICO": 0.6, "POP": 0.4}),
    "fisarmonica": (["Accordion", "Harmonica", "Mandolin", "Banjo", "Bagpipes"], {"ACUSTICO": 1.0}),
    "contrabbasso": (["Double bass", "Pizzicato"], {"ACUSTICO": 0.6, "CLASSICA": 0.4}),
    "synth": (["Synthesizer", "Sampler", "Drum machine", "Scratching (performance technique)"],
              {"DANCE": 0.6, "URBAN": 0.4}),
}
VOTO_STRUMENTI = 0.25    # peso di uno strumento ben presente, rispetto ai generi di YAMNet (che sommano a 1)
PRESENZA = 0.05          # probabilità YAMNet a cui uno strumento è presente al 63 %
# bassi
BASSO_OGNI_S = 0.05      # una FFT lunga ogni tanto
BASSO_FINESTRA_S = 8.0   # caratteristiche dei bassi sugli ultimi ... secondi
B_SUB = (20, 60)         # sub-basso
B_BASSO = (60, 250)      # basso
B_NOTA = (30, 250)       # dove si cerca la nota del basso

LUMINOSO = ["Happy music", "Exciting music"]
INTENSO = ["Sad music", "Tender music", "Scary music", "Angry music"]
TENERO = ["Tender music", "Sad music", "Lullaby"]

# BATTERIA: rullante = attacco insieme nel corpo e nel fruscio; colpi = cassa, rullante, tom (senza i piatti)
B_RULL_CORPO = (150, 400)
B_RULL_FRUSCIO = (1000, 5000)
B_COLPI = (50, 5000)
RULLANTE_PAUSA_S = 0.10  # al massimo un rullante ogni ...
COLPO_PAUSA_S = 0.07     # colpi di batteria distinti (sedicesimi fino a ~210 BPM)
FILL_COLPI = 3           # fill: almeno tanti colpi nell'ultimo battito (2 non di cassa)...
FILL_RAPPORTO = 1.8      # ... tante volte più fitti del groove degli ultimi 8 s, per almeno mezzo battito,
FILL_BATTERIA = 0.5      # ... con una batteria vera (non gli attacchi di un pianoforte)

# bande per il flusso spettrale e l'energia
B_BASSI = (30, 150)
B_ALTI = (3000, 16000)


class _Storia:
    """Buffer circolare di righe (una per frame), letto in ordine con ultime(n)."""

    def __init__(self, n, cols):
        self.a = np.zeros((n, cols), np.float32)
        self.n, self.i, self.pieno = n, 0, False

    def add(self, row):
        self.a[self.i] = row
        self.i = (self.i + 1) % self.n
        self.pieno = self.pieno or self.i == 0

    def ultime(self, k):
        disp = self.n if self.pieno else self.i
        k = min(k, disp)
        if k <= 0:
            return self.a[:0]
        s = (self.i - k) % self.n
        return self.a[s:s + k] if s + k <= self.n else np.concatenate([self.a[s:], self.a[:self.i]])

    @property
    def count(self):
        return self.n if self.pieno else self.i


C_DB, C_FLUX, C_BASSI, C_ALTI, C_EBASSI, C_DBV = range(6)   # C_DBV: livello PRIMA del guadagno (autogain)
NCOL = 6


def _ricampiona(x, n):
    """Ricampionamento a banda limitata via FFT (x -> n campioni)."""
    X = np.fft.rfft(x)
    m = n // 2 + 1
    Y = np.zeros(m, complex)
    k = min(m, len(X))
    Y[:k] = X[:k]
    return (np.fft.irfft(Y, n) * (n / len(x))).astype(np.float32)


class Analizzatore:
    def __init__(self, sr=48000, yamnet=True):
        self.sr = sr
        self.hop = 512 * max(1, round(sr / 48000))
        self.nfft = self.hop * 2
        self.dt = self.hop / sr                         # ~10,7 ms
        self.win = np.hanning(self.nfft).astype(np.float32)
        fr = np.fft.rfftfreq(self.nfft, 1 / sr)
        self.m_bassi = (fr >= B_BASSI[0]) & (fr < B_BASSI[1])
        self.m_alti = (fr >= B_ALTI[0]) & (fr < B_ALTI[1])
        self.m_rc = (fr >= B_RULL_CORPO[0]) & (fr < B_RULL_CORPO[1])
        self.m_rf = (fr >= B_RULL_FRUSCIO[0]) & (fr < B_RULL_FRUSCIO[1])
        self.m_colpi = (fr >= B_COLPI[0]) & (fr < B_COLPI[1])
        self.buf = np.zeros(self.nfft, np.float32)
        self.pend = np.zeros(0, np.float32)
        self.raw = np.zeros(int(sr * 1.0), np.float32)  # ultimo secondo, per YAMNet e i bassi
        # bassi: FFT lunga (8192 a 44,1/48 kHz: ~5,5 Hz di risoluzione)
        self.nb = 8192 * max(1, round(sr / 48000))
        self.win_b = np.hanning(self.nb).astype(np.float32)
        fb = np.fft.rfftfreq(self.nb, 1 / sr)
        self.mb_sub = (fb >= B_SUB[0]) & (fb < B_SUB[1])
        self.mb_basso = (fb >= B_BASSO[0]) & (fb < B_BASSO[1])
        self.mb_tot = (fb >= B_SUB[0]) & (fb < 16000)
        self.mb_nota = (fb >= B_NOTA[0]) & (fb < B_NOTA[1])
        self.fb_nota = fb[self.mb_nota]
        self._basso_ogni = max(1, int(round(BASSO_OGNI_S / self.dt)))
        self._n_frame = 0
        self.bassi = deque(maxlen=int(BASSO_FINESTRA_S / BASSO_OGNI_S))   # (dB tot, dB bassi, quota sub, semitono)
        self.prev_lm = None
        self.agc = 1e-3                                  # livello medio recente (rende il flusso indipendente dal volume)
        self.gain = 1.0
        self.st = _Storia(int(round(FINESTRA_S * 1.5 / self.dt)), NCOL)
        self.t_frame = 0.0
        # eventi veloci
        self.colpi = 0
        self.kick_env = 0.0
        self._kick_hist = deque(maxlen=int(1.0 / self.dt))
        self._flux_hist = deque(maxlen=int(1.5 / self.dt))
        self._eb_prev = deque([0.0] * 3, maxlen=3)
        self.last_kick = -1e9
        self.last_lampo = -1e9
        self.kick_times = deque(maxlen=64)
        # rullante, colpi di batteria, fill
        self.snare_env = 0.0
        self.last_snare = self.last_colpo = -1e9
        self.snare_times = deque(maxlen=64)
        self.colpo_times = deque(maxlen=256)
        self.tipo_colpi = deque(maxlen=64)     # (t, "K"/"S"/"C")
        self._sn_hist = deque(maxlen=int(1.5 / self.dt))
        self._cp_hist = deque(maxlen=int(1.5 / self.dt))
        self.batteria = []               # colpi in arrivo: "K" cassa, "S" rullante, "C" altro colpo
        self.batteria_tick = []          # colpi dell'ultimo tick (letti dal ponte dopo tick())
        self.fill = False                # fill in corso
        self.fill_since = None
        self.dopo_fill = False           # True nel tick del primo battito dopo un fill (cambio di gioco)
        self._fill_finito = None
        self._denso_da = None
        # battito
        self.bpm = 0.0
        self.chiarezza = 0.0
        self.periodo = None
        self.prossimo = None
        self.n_battito = 0
        self.battiti = []
        self._next_tempo = 0.0
        self._ottava_da = None
        self.beat_hist = deque(maxlen=64)
        self.down_score = np.zeros(4)
        # stile
        self.yam = None                  # yamnet: True = carica la rete, False = solo ritmo, oppure una YAMNet già pronta
        if yamnet is True:
            try:
                from .yamnet import YAMNet
                self.yam = YAMNet()
            except Exception as ex:      # noqa: BLE001  (pesi mancanti: si va col solo ritmo)
                print(f"! YAMNet non disponibile: {ex}")
        elif yamnet:
            self.yam = yamnet
        if self.yam:
            idx = lambda names: [self.yam.indice(n) for n in names]   # noqa: E731
            self.idx_gen = {k: idx(v) for k, v in GENERI.items()}
            self.idx_lum, self.idx_int, self.idx_ten = idx(LUMINOSO), idx(INTENSO), idx(TENERO)
            self.idx_music = self.yam.indice("Music")
            self.idx_speech = self.yam.indice("Speech")
            self.idx_voce = {k: idx(v) for k, v in VOCE.items()}
            self.idx_str = {k: idx(v[0]) for k, v in STRUMENTI.items()}
        self.prob = None                 # probabilità YAMNet accumulate
        self.generi = {}                 # punteggi dei generi (0-1, somma 1)
        self.voce = {}                   # canto / rap / coro: presenza 0-1
        self.strumenti = {}              # strumento: presenza 0-1
        self.mood = "ATTESA"
        self.mood_since = -1e9
        self.cand, self.cand_since = "ATTESA", 0.0
        self.punteggi = {}
        self.carattere = 0.0             # >0 luminoso, <0 intenso
        self.tavolozza = 0               # 0-1 luminose, 2-3 intense (vedi generator.STILI)
        self.n_brano = 0
        self.livello = 1
        self.liv_cand, self.liv_since = 1, 0.0
        self.liv_at = 0.0                # quando è cambiato il livello
        self.drop = False
        self.last_sound = -1e9
        self.sound_since = None
        self.last_beat_ok = -1e9
        self._next_stile = 0.0
        self.loud_hist = deque(maxlen=int(90 / 0.5))   # livello ogni 0,5 s, ultimi 90 s
        self.livelli_db = deque(maxlen=int(60 / 0.5))  # volume del momento, ogni 0,5 s, ultimo minuto
        self._vol = deque(maxlen=int(4.0 / LIVELLO_OGNI_S))   # (t, volume del momento) per i salti
        self._next_liv = self._next_hist = 0.0
        self._f_ritmo = {}
        self.luce = 0.7
        self._t = None
        self.f = {}

    # ------------------------------------------------------------------ ingresso
    def feed(self, x, t):
        """Blocco mono float32 i cui ultimi campioni sono arrivati all'istante t."""
        x = np.asarray(x, np.float32) * self.gain
        if len(x) >= len(self.raw):
            self.raw[:] = x[-len(self.raw):]
        else:
            self.raw = np.roll(self.raw, -len(x))
            self.raw[-len(x):] = x
        self.pend = np.concatenate([self.pend, x]) if self.pend.size else x
        n = self.pend.size // self.hop
        for k in range(n):
            tf = t - (self.pend.size - (k + 1) * self.hop) / self.sr
            self._frame(self.pend[k * self.hop:(k + 1) * self.hop], tf)
        self.pend = self.pend[n * self.hop:]

    def _frame(self, h, t):
        self.buf = np.concatenate([self.buf[self.hop:], h])
        self.t_frame = t
        rms = float(np.sqrt(np.mean(h * h)) + 1e-9)
        db = 20 * math.log10(rms)
        if db > SILENZIO_DB:
            self.agc += (rms - self.agc) * 0.004          # ~2,5 s
        mag = np.abs(np.fft.rfft(self.buf * self.win))
        lm = np.log1p(mag * (30.0 / (self.agc * self.nfft ** 0.5)))
        if self.prev_lm is None:
            self.prev_lm = lm
        d = lm - self.prev_lm
        self.prev_lm = lm
        np.maximum(d, 0, out=d)
        flux = float(d.mean())
        fb = float(d[self.m_bassi].mean())
        fa = float(d[self.m_alti].mean())
        eb = 10 * math.log10(float((mag[self.m_bassi] ** 2).sum()) + 1e-12)
        dbv = db - 20 * math.log10(max(self.gain, 1e-6))   # le differenze di volume vere (l'autogain le appiattisce)
        self.st.add((db, flux, fb, fa, eb, dbv))
        self._n_frame += 1
        if self._n_frame % self._basso_ogni == 0:
            self._basso()
        if db > SILENZIO_DB:
            if self.sound_since is None or t - self.last_sound > 1.0:
                self.sound_since = t
            self.last_sound = t
        self._veloci(t, db, eb, flux)
        if db > SILENZIO_DB + 6:
            self._batteria(t, d)

    def _basso(self):
        """FFT lunga sull'audio recente: energia di bassi e sub-basso, nota del basso (picco tra 30 e 250 Hz)."""
        x = self.raw[-self.nb:]
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        if 20 * math.log10(rms) <= SILENZIO_DB:
            self.bassi.append((-120.0, -120.0, 0.0, float("nan")))
            return
        p = np.abs(np.fft.rfft(x * self.win_b)) ** 2
        es, eb, et = float(p[self.mb_sub].sum()), float(p[self.mb_basso].sum()), float(p[self.mb_tot].sum())
        q = p[self.mb_nota]
        k = int(np.argmax(q))
        f0 = float(self.fb_nota[k])
        if 0 < k < len(q) - 1:                               # interpolazione parabolica (in dB)
            a_, b_, c_ = (10 * math.log10(float(v) + 1e-20) for v in q[k - 1:k + 2])
            den = a_ - 2 * b_ + c_
            if den < 0:
                f0 += 0.5 * (a_ - c_) / den * (self.fb_nota[1] - self.fb_nota[0])
        self.bassi.append((10 * math.log10(et + 1e-20), 10 * math.log10(es + eb + 1e-20),
                           es / (es + eb + 1e-20), 12 * math.log2(max(f0, 20.0) / 55.0)))

    def _carattere_bassi(self):
        """-> {basso_db: peso dei bassi sul totale (dB), sub: quota del sub-basso (0-1), note_basso: note/s}."""
        if len(self.bassi) < int(2.0 / BASSO_OGNI_S):
            return {}
        B = np.array(self.bassi, np.float32)
        snd = B[:, 0] > -119
        if snd.sum() < int(1.5 / BASSO_OGNI_S):
            return {}
        A = B[snd]
        out = {"basso_db": float(np.median(A[:, 1] - A[:, 0])), "sub": float(np.median(A[:, 2]))}
        # note: salti di almeno ~1 semitono tra due misure in cui il basso suona davvero (sopra il 40° percentile)
        forte = snd & (B[:, 1] > np.percentile(A[:, 1], 40))
        d = np.abs(np.diff(B[:, 3]))
        ok = forte[1:] & forte[:-1]
        if ok.sum() >= 10:
            out["note_basso"] = float(np.sum((d[ok] > 0.7) & (d[ok] < 13)) / (ok.sum() * BASSO_OGNI_S))
        return out

    def _batteria(self, t, d):
        """Rullante (attacco insieme in corpo e fruscio) e colpi di batteria (50-5000 Hz: cassa, rullante, tom; i
        piatti stanno sopra), con soglie adattive sull'ultimo secondo e mezzo."""
        sn = float(min(d[self.m_rc].mean(), d[self.m_rf].mean()))   # entrambe le bande, non solo una
        cp = float(d[self.m_colpi].mean())
        sh, ch = self._sn_hist, self._cp_hist
        if len(sh) > 40:
            a = np.fromiter(sh, np.float32)
            thr = max(float(np.median(a) + 3.0 * a.std()), 0.08)
            if sn > thr and t - self.last_snare > RULLANTE_PAUSA_S and t - self.last_kick > 0.03:
                self.last_snare = t
                self.snare_times.append(t)
                self.snare_env = max(self.snare_env, min(1.0, 0.6 + (sn - thr) / (3 * thr)))
                self.batteria.append("S")
            c = np.fromiter(ch, np.float32)
            cthr = max(float(np.median(c) + 2.5 * c.std()), 0.06)
            if cp > cthr and t - self.last_colpo > COLPO_PAUSA_S:
                self.last_colpo = t
                self.colpo_times.append(t)
                tipo = "S" if t - self.last_snare < 0.03 else "K" if t - self.last_kick < 0.03 else "C"
                self.tipo_colpi.append((t, tipo))
                if tipo != "S":
                    self.batteria.append(tipo)
        sh.append(sn)
        ch.append(cp)

    def _fill(self, now):
        """Fill: nell'ultimo battito i colpi sono almeno FILL_COLPI e FILL_RAPPORTO volte più fitti del groove degli
        ultimi 8 s. Finito il fill, il primo battito è "dopo_fill" (lì si cambia gioco)."""
        self.dopo_fill = False
        per = self.periodo
        if not per or self.mood not in RITMATI or self.f.get("batteria", 0.0) < FILL_BATTERIA:
            self.fill, self.fill_since, self._fill_finito = False, None, None
            return
        ct = [x for x in self.colpo_times if x > now - 8.0]
        recenti = sum(1 for x in ct if x > now - per)
        groove = sum(1 for x in ct if x <= now - 2 * per) / max(1.0, (8.0 - 2 * per) / per)   # colpi per battito
        non_cassa = sum(1 for x, k in self.tipo_colpi if x > now - per and k != "K")
        denso = recenti >= FILL_COLPI and non_cassa >= 2 and recenti >= FILL_RAPPORTO * max(groove, 1.0)
        if denso and self._denso_da is None:
            self._denso_da = now
        elif not denso:
            self._denso_da = None
        fill = denso and now - self._denso_da >= 0.35 * per
        if fill and not self.fill:
            self.fill_since = now
        if self.fill and not fill:
            self._fill_finito = now
        self.fill = fill
        if fill:
            self._fill_finito = None
        if self._fill_finito is not None and self.battiti:
            if now - self._fill_finito < 2 * per and self.battiti[-1][1] == 0:
                self.dopo_fill = True                  # il fill porta sull'1: lì si cambia
            if self.battiti[-1][1] == 0 or now - self._fill_finito >= 2 * per:
                self._fill_finito = None

    def _veloci(self, t, db, eb, flux):
        """Cassa (salto di energia nei bassi) e accenti forti, con soglie adattive sull'ultimo secondo."""
        kick = max(0.0, eb - max(self._eb_prev))          # dB di crescita dei bassi negli ultimi 3 frame
        self._eb_prev.append(eb)
        kh, fh = self._kick_hist, self._flux_hist
        if len(kh) > 30 and db > SILENZIO_DB + 6:
            a = np.fromiter(kh, np.float32)
            thr = max(float(np.percentile(a, 90)), 3.0)
            if kick > thr and t - self.last_kick > 0.15:
                self.last_kick = t
                self.kick_times.append(t)
                self.kick_env = max(self.kick_env, min(1.0, 0.6 + (kick - thr) / 12))
            o = np.fromiter(fh, np.float32)
            othr = float(np.median(o) + 5.0 * o.std())
            if flux > othr and flux > 0.12 and t - self.last_lampo > LAMPO_PAUSA_S:
                self.last_lampo = t
                self.colpi += 1
        kh.append(kick)
        fh.append(flux)

    # ------------------------------------------------------------------ tempo e battito
    def _tempo(self, t):
        n = int(FINESTRA_S / self.dt)
        S = self.st.ultime(n)
        if S.shape[0] < int(2.5 / self.dt):
            return
        o = S[:, C_FLUX] + 0.5 * S[:, C_BASSI]
        o = o - np.convolve(o, np.ones(31) / 31, mode="same")
        np.maximum(o, 0, out=o)
        L = o.size
        F = np.fft.rfft(o, 2 * L)
        ac = np.fft.irfft(F * np.conj(F))[:L]
        if ac[0] <= 1e-9:
            self.chiarezza = 0.0
            return
        ac /= ac[0]
        lo, hi = int(60 / (200 * self.dt)), min(L // 2 - 1, int(60 / (55 * self.dt)))
        lags = np.arange(lo, hi + 1)
        bpms = 60 / (lags * self.dt)
        prior = np.exp(-0.5 * (np.log2(bpms / 120) / 0.8) ** 2)
        comb = ac[lags] + 0.5 * ac[np.minimum(2 * lags, L - 1)] + 0.25 * ac[np.minimum(4 * lags, L - 1)]
        sc = comb * (0.4 + 0.6 * prior)
        k = int(np.argmax(sc))
        lag = float(lags[k])
        if 0 < k < len(lags) - 1:
            a_, b_, c_ = sc[k - 1], sc[k], sc[k + 1]
            den = a_ - 2 * b_ + c_
            if den < 0:
                lag += 0.5 * (a_ - c_) / den
        # metà tempo? (ballo letto a 64 invece di 128): se a metà periodo la periodicità è quasi uguale, raddoppia
        if 55 <= 60 / (lag * self.dt) <= 75 and lag / 2 >= lo:
            h = int(round(lag / 2))
            if ac[h] >= 0.8 * ac[int(round(lag))]:
                lag /= 2
                k = int(np.argmin(np.abs(lags - lag)))
        self.chiarezza = float(max(0.0, ac[int(round(lag))]))
        # fase: la posizione che somma più energia su 4 periodi all'indietro
        e = S[:, C_FLUX] + 1.0 * S[:, C_BASSI]
        nb = int(min(4, (L - 2) // lag))
        P = lag
        best, bphi = -1.0, 0
        steps = np.arange(nb) * P
        for phi in range(int(P)):
            idx = (L - 1 - phi - steps).astype(int)
            s = float(e[idx].sum() + 0.5 * (e[np.maximum(idx - 1, 0)].sum() + e[np.minimum(idx + 1, L - 1)].sum()))
            if s > best:
                best, bphi = s, phi
        last_beat = self.t_frame - bphi * self.dt
        per = P * self.dt
        # errori d'ottava (tempo letto doppio o dimezzato per un attimo): accettati solo se durano 4 s
        if self.periodo is not None:
            ratio = per / self.periodo
            if 1.85 < ratio < 2.15 or 0.46 < ratio < 0.54:
                if self._ottava_da is None:
                    self._ottava_da = t
                if t - self._ottava_da < 4.0:
                    per = per / round(ratio) if ratio > 1 else per * round(1 / ratio)
                    last_beat = self.t_frame - (bphi % max(1, int(round(per / self.dt)))) * self.dt
            else:
                self._ottava_da = None
        if self.periodo is None or abs(per / self.periodo - 1) > 0.05:
            self.periodo = per
            self.prossimo = last_beat + per * math.ceil((t + ANTICIPO_S - last_beat) / per + 1e-9)
        else:
            self.periodo += (per - self.periodo) * 0.15
            pred = last_beat + self.periodo * round((self.prossimo - last_beat) / self.periodo)
            err = pred - self.prossimo
            if abs(err) < self.periodo * 0.45:
                self.prossimo += err * 0.35
        self.bpm = 60 / self.periodo

    def _emetti_battiti(self, now):
        self.battiti = []
        if self.periodo is None or self.prossimo is None:
            return
        ok = self.chiarezza >= 0.10 and now - self.last_sound < 0.5
        while self.prossimo <= now + ANTICIPO_S:
            bt = self.prossimo
            self.prossimo += self.periodo
            if bt < now - 0.3:          # battiti persi (pausa del ciclo): non si recuperano
                continue
            self.n_battito += 1
            self.beat_hist.append(bt)
            pos = self.n_battito % 4    # battere: la posizione (mod 4) dove la cassa colpisce più spesso
            hit = any(abs(k - bt) < 0.07 for k in list(self.kick_times)[-6:])
            self.down_score *= 0.97
            self.down_score[pos] += 1.0 if hit else 0.0
            if ok:
                self.last_beat_ok = now
                self.battiti.append((bt, (self.n_battito - int(np.argmax(self.down_score))) % 4))

    # ------------------------------------------------------------------ ritmo, generi, stile
    def _ritmo(self, t):
        S = self.st.ultime(int(FINESTRA_S / self.dt))
        if S.shape[0] < 50:
            return {}
        snd = S[:, C_DB] > SILENZIO_DB
        f = {"suono": float(snd.mean())}
        if snd.sum() < 30:
            return f
        A = S[snd]
        kt = [k for k in self.kick_times if k > t - FINESTRA_S]
        f.update(loud=float(np.percentile(A[:, C_DB], 75)), flusso_alti=float(A[:, C_ALTI].mean()),
                 flusso=float(A[:, C_FLUX].mean()), chiarezza=self.chiarezza, bpm=self.bpm,
                 cassa_s=len(kt) / FINESTRA_S)
        # batteria: battito chiaro + attacchi nelle alte (piatti, rullante) -> 0..1
        f["batteria"] = float(_sig(self.chiarezza, 0.28, 0.06) * _sig(f["flusso_alti"], 0.075, 0.015))
        f.update(self._carattere_bassi())
        return f

    def _generi(self, now):
        if not self.yam or now - self.last_sound > 0.5:
            return
        x16 = _ricampiona(self.raw[-int(self.sr * 0.975):], 15600)
        p = self.yam.classifica(x16)
        music = float(p[self.idx_music])
        k = 1 - math.exp(-0.5 / MEMORIA_STILE_S) if self.prob is not None else 1.0
        w = min(1.0, 0.3 + music)             # parlato/rumore pesano meno
        self.prob = p if self.prob is None else self.prob + (p - self.prob) * k * w
        g = {s: float(self.prob[ix].sum()) for s, ix in self.idx_gen.items()}
        tot = sum(g.values()) or 1.0
        self.generi = {s: v / tot for s, v in g.items()}
        lum = float(self.prob[self.idx_lum].sum())
        inten = float(self.prob[self.idx_int].sum())
        self.carattere = (lum - inten) / (lum + inten + 1e-6)
        self.f["tenero"] = float(self.prob[self.idx_ten].sum() / (lum + inten + 1e-6))
        self.f["musica"] = music
        self.f["parlato"] = float(p[self.idx_speech])
        pres = lambda ix: 1 - math.exp(-float(self.prob[ix].sum()) / PRESENZA)   # noqa: E731
        # la voce si sente meno dei generi: soglie più basse (canto ~0,02-0,03 nei brani cantati, 0 nelle basi)
        self.voce = {k: _sig(float(self.prob[ix].sum()), 0.012 if k != "rap" else 0.006, 0.004 if k != "rap" else 0.002)
                     for k, ix in self.idx_voce.items()}
        self.strumenti = {k: pres(ix) for k, ix in self.idx_str.items()}

    def _punteggi(self, f):
        """Punteggio di ogni stile: generi di YAMNet + strumenti e voce, corretti col ritmo e coi bassi misurati."""
        bat, bpm = f.get("batteria", 0.0), f.get("bpm", 0.0)
        g = dict(self.generi) if self.generi else {s: 1 / 6 for s in GENERI}
        if not self.generi:           # senza YAMNet: solo ritmo
            g = {"CLASSICA": 1 - bat, "POP": bat * 0.6, "DANCE": bat * _sig(f.get("cassa_s", 0), 1.8, 0.2) *
                 _tra(bpm, 115, 150, 8), "URBAN": 0.0, "ROCK": 0.0, "ACUSTICO": 0.0}
        p = {s: g.get(s, 0.0) for s in STILI if s != "ATTESA"}
        # --- voce e strumenti (YAMNet): voti in più ai generi
        canto, rap, coro = (self.voce.get(k, 0.0) for k in ("canto", "rap", "coro"))
        for nome, (_, voti) in STRUMENTI.items():
            e = self.strumenti.get(nome, 0.0)
            if nome == "piano":       # piano e voce: canzone (pop, ballata); piano solo: classica
                voti = {"POP": canto, "CLASSICA": 1 - canto}
            for s, v in voti.items():
                p[s] += VOTO_STRUMENTI * e * v
        p["URBAN"] += 0.4 * rap                      # il rap è il segno più chiaro dell'hip hop
        p["CLASSICA"] *= 1 - 0.6 * canto * (1 - coro)   # una voce che canta (non un coro): è una canzone
        p["POP"] += 0.1 * canto
        p["CLASSICA"] += 0.1 * coro
        # --- bassi: sub-basso = produzione elettronica (dance, urban); basso pesante e lento = hip hop
        if "sub" in f:
            el = _sig(f["sub"], 0.15, 0.04)
            pesante = _sig(f["basso_db"], -3.5, 1.0)
            for s in ("DANCE", "URBAN"):
                p[s] *= 0.6 + 0.8 * el
            for s in ("ACUSTICO", "CLASSICA"):
                p[s] *= 1 - 0.5 * el
            b = bpm / 2 if bpm > 130 else bpm      # trap/hip hop letto a tempo doppio
            p["URBAN"] += 0.5 * bat * pesante * el * _tra(b, 70, 100, 6)
        else:
            el = 0.0
        note = f.get("note_basso")
        if note is not None:
            p["DANCE"] *= 1 + 0.3 * _sig(note, 8.5, 0.5)    # basso in levare tra le casse
        # batteria evidente -> non è classica; nessuna batteria -> poco probabili gli stili da ballo
        p["CLASSICA"] *= 1 - 0.8 * bat
        for s in ("DANCE", "URBAN", "ROCK"):
            p[s] *= 0.35 + 0.65 * bat
        # dance fuori tempo (sotto i 100 BPM) somiglia di più a urban/hip hop; urban veloce a dance
        if 0 < bpm < 100:
            p["URBAN"] += p["DANCE"] * 0.6
            p["DANCE"] *= 0.4
        # LENTO: un brano con battito ma lento, tenero/triste con batteria leggera, o con le note del basso che
        # cambiano piano (l'armonia lenta delle ballate: non si sbaglia d'ottava come il BPM) in un brano tenero
        # (un valzer o un liscio hanno anche loro il basso lento, ma sono allegri)
        lento_bpm = _sig(LENTO_BPM - bpm, 0, 4) if bpm else 0.0
        tenero = self.f.get("tenero", 0.0)          # da YAMNet (in self.f, non nel ritmo)
        armonia = _sig(3.6 - note, 0, 0.4) * _sig(tenero, 0.5, 0.1) if note is not None else 0.0
        non_veloce = _sig(5.0 - note, 0, 0.5) if note is not None else 1.0   # basso fitto: hip hop, pop ritmato
        canzone = p["POP"] + p["ACUSTICO"] + 0.5 * p["URBAN"]
        base = canzone + 0.5 * p["CLASSICA"]
        p["LENTO"] = max(base * lento_bpm * _sig(bat + f.get("chiarezza", 0), 0.3, 0.08),
                         base * _sig(tenero, 0.55, 0.1) * _sig(bat, 0.25, 0.1) * non_veloce,
                         (canzone + 0.5 * p["CLASSICA"] * _sig(bat, 0.5, 0.1)) * armonia) * 0.9
        for s in ("POP", "ACUSTICO"):
            p[s] *= 1 - 0.5 * armonia
        return p

    def sento(self):
        """Bassi, voce e strumenti in parole (pagina e log)."""
        f, out = self.f, {}
        if "sub" in f:
            peso = "pesanti" if f["basso_db"] > -3.5 else "leggeri" if f["basso_db"] < -8 else "medi"
            sub = ", sub profondo" if f["sub"] > 0.25 else ", sub" if f["sub"] > 0.12 else ""
            n = f.get("note_basso")
            mov = "" if n is None else ", note lente" if n < 3.6 else ", note veloci" if n > 8.5 else ""
            out["bassi"] = peso + sub + mov
        v = [k for k, x in sorted(self.voce.items(), key=lambda kv: -kv[1]) if x > 0.5]
        out["voce"] = ", ".join(v) if v else "–"
        st = [k for k, x in sorted(self.strumenti.items(), key=lambda kv: -kv[1]) if x > 0.3][:3]
        out["strumenti"] = ", ".join(st) if st else "–"
        return out

    def _stile(self, t):
        f = self._ritmo(t)
        self.f.update(f)
        self._generi(t)
        silenzio = t - self.last_sound >= SILENZIO_S
        if silenzio:
            raw = "ATTESA"
            self.prob, self.generi, self.punteggi = None, {}, {}
            self.voce, self.strumenti = {}, {}
        elif "loud" not in f:
            raw = self.mood
        else:
            self.punteggi = self._punteggi(f)
            raw = max(self.punteggi, key=self.punteggi.get)
            cur = self.punteggi.get(self.mood, 0.0)
            if self.mood in self.punteggi and self.punteggi[raw] < cur * STILE_MARGINE:
                raw = self.mood                     # non abbastanza meglio dello stile in corso
            # break: in uno stile ritmato il battito sparisce per poco (DJ, ponte) -> resta lo stile
            if self.mood in RITMATI and raw == "CLASSICA" and t - self.last_beat_ok < BREAK_MAX_S:
                raw = self.mood
            self.loud_hist.append(f["loud"])
        if raw != self.cand:
            self.cand, self.cand_since = raw, t
        attesa = STILE_CONFERMA_S
        if raw == "ATTESA":
            attesa = 0.0
        elif self.mood == "ATTESA":
            attesa = 1.0                           # dopo il silenzio: il tempo di un paio di analisi
        if self.cand != self.mood and t - self.cand_since >= attesa and \
                (t - self.mood_since >= STILE_MIN_S or self.cand == "ATTESA" or self.mood == "ATTESA"):
            self.mood, self.mood_since = self.cand, t
            self.livello = self.liv_cand = 1
            self.n_brano += 1
            self.tavolozza = (0 if self.carattere >= -0.1 else 2) + self.n_brano % 2
            self.livelli_db.clear()                 # brano nuovo: il riferimento dell'energia riparte
        # tavolozza: il carattere si decide nei primi secondi del brano e poi resta (niente salti a metà canzone);
        # a ogni brano nuovo si alterna tra le due tavolozze dello stesso carattere
        if self.mood != "ATTESA" and t - self.mood_since < 12:
            if self.carattere > 0.15:
                self.tavolozza = self.n_brano % 2
            elif self.carattere < -0.15:
                self.tavolozza = 2 + self.n_brano % 2
        self._f_ritmo = f

    def _livello(self, t):
        """Energia del momento rispetto alla canzone: 0 calmo (strofa, break), 1 medio, 2 pieno (ritornello, drop).
        Sul volume PRIMA dell'autogain, ogni 0,1 s su 0,6 s; un salto di volume (≥ SALTO_DB rispetto ai 3 s prima,
        es. dal ritornello alla strofa) cambia subito, gli altri cambi dopo una breve conferma."""
        self.drop = False
        f = self._f_ritmo
        if "loud" not in f or len(self.loud_hist) < 4 or self.mood == "ATTESA":
            return
        S = self.st.ultime(int(LIVELLO_FINESTRA_S / self.dt))
        now_db = float(np.percentile(S[:, C_DBV], 75))
        if t >= self._next_hist:
            self._next_hist = t + 0.5
            self.livelli_db.append(now_db)
        prima = [v for tv, v in self._vol if t - 3.6 <= tv <= t - 0.8]
        self._vol.append((t, now_db))
        salto = 0
        if len(prima) >= 10:
            rif = float(np.median(prima))
            salto = 1 if now_db > rif + SALTO_DB else -1 if now_db < rif - SALTO_DB else 0
        h = np.array(self.livelli_db) if self.livelli_db else np.array([now_db])
        med = float(np.median(h))
        span = max(4.0, float(np.percentile(h, 90) - np.percentile(h, 10)))
        rel = (now_db - med) / span
        kick_now = sum(1 for k in self.kick_times if k > t - 1.5) >= 2
        if self.mood in ("DANCE", "URBAN") and not kick_now and rel < 0.3:
            liv = 0                                   # senza cassa: break
        elif rel > 0.12 + (0.0 if self.livello == 2 else 0.12):     # isteresi
            liv = 2
        elif rel < -0.2 - (0.0 if self.livello == 0 else 0.12):
            liv = 0
        else:
            liv = 1
        if salto < 0 and liv >= self.livello:
            liv = max(0, self.livello - 1)            # il volume è crollato: almeno un gradino sotto
        if liv != self.liv_cand:
            self.liv_cand, self.liv_since = liv, t
        conferma = LIVELLO_CONFERMA_POP_S if self.mood == "POP" else LIVELLO_CONFERMA_S
        tenuto = t - self.liv_at >= LIVELLO_TENUTA_S
        if self.livello == 0 and liv == 2 and kick_now and self.mood in RITMATI:
            self.livello, self.liv_at = 2, t
            self.drop = True                          # dal calmo al pieno con la cassa che rientra: subito
        elif liv != self.livello and (salto * (liv - self.livello) > 0 or (tenuto and t - self.liv_since >= conferma)):
            self.livello, self.liv_at = liv, t        # salto di volume nella stessa direzione: subito
        self.f.update(livello_db=now_db, rif_db=med + 0.12 * span)

    # ------------------------------------------------------------------ tick
    def tick(self, now):
        dt = 0.0 if self._t is None else max(0.0, now - self._t)
        self._t = now
        if self.st.count and now >= self._next_tempo:
            self._next_tempo = now + 0.25
            self._tempo(self.t_frame)
        self._emetti_battiti(now)
        self._fill(now)
        if now >= self._next_stile:
            self._next_stile = now + 0.5
            self._stile(now)
        drop = False
        if now >= self._next_liv:
            self._next_liv = now + LIVELLO_OGNI_S
            self._livello(now)
            drop = self.drop
        self.drop = drop
        imp, tau, base = CARATTERE[self.mood]
        if dt:
            self.kick_env *= math.exp(-dt / tau)
            self.snare_env *= math.exp(-dt / (tau * 0.6))
        if self.mood == "ATTESA":
            target = base
        else:
            S = self.st.ultime(int(0.25 / self.dt))
            db = float(S[:, C_DBV].max()) if S.shape[0] else -90.0
            ref = self.f.get("rif_db", db)
            e = max(0.0, min(1.0, 1 + (db - ref) / 15))
            # cassa e rullante pulsano la luce (il rullante un po' meno, e più corto)
            rull = 1.0 if self.mood == "ROCK" else 0.7
            target = base + (1 - base) * e * (1 - imp) + imp * max(self.kick_env, rull * self.snare_env)
            target = max(base, min(1.0, target))
        tau_l = 0.025 if target > self.luce else 0.10 + tau * 0.4
        if dt:
            self.luce += (target - self.luce) * (1 - math.exp(-dt / tau_l))
        colpi, self.colpi = self.colpi, 0
        self.batteria_tick, self.batteria = self.batteria, []
        return self.mood, self.luce, colpi


class Ingresso:
    """Misura del segnale IN INGRESSO (prima del guadagno) e guadagno automatico.

    - picco (dBFS, con tenuta che scende di 20 dB/s), RMS (dBFS, ~300 ms), clip: campioni a fondo scala
      (|x| >= 0.999) negli ultimi 2 s e numero di episodi;
    - autogain: porta l'RMS verso OBIETTIVO_DB; scende in fretta (6 dB/s) se il segnale cresce, sale più piano (4 dB/s),
      resta fermo nel silenzio (così il rumore di fondo non viene amplificato); tra -12 e +40 dB.
    Il guadagno serve all'ANALISI (il segnale non torna a nessuna uscita): non può far clippare niente.
    """
    OBIETTIVO_DB = -18.0
    MIN_DB, MAX_DB = -12.0, 40.0
    SILENZIO_IN_DB = -65.0

    def __init__(self):
        self.picco_db = -120.0
        self.rms_db = -120.0
        self._ms = 0.0
        self.gain_db = 0.0
        self.auto = True
        self.clip_t = -1e9
        self.clip_n = 0
        self._t = None

    def misura(self, x, t, picchi=None):
        """Blocco mono (e picchi per canale, se ci sono) PRIMA del guadagno."""
        if not len(x):
            return
        dt = 0.0 if self._t is None else max(0.0, min(0.5, t - self._t))
        self._t = t
        pk = float(np.max(picchi)) if picchi is not None and len(picchi) else float(np.abs(x).max())
        if pk >= 0.999:
            if t - self.clip_t > 0.25:      # episodi distinti
                self.clip_n += 1
            self.clip_t = t
        self.picco_db = max(20 * math.log10(pk + 1e-9), self.picco_db - 20 * dt)
        a = 1 - math.exp(-dt / 0.3) if dt else 0.05
        self._ms += (float(np.mean(x * x)) - self._ms) * a
        self.rms_db = 10 * math.log10(self._ms + 1e-12)
        if self.auto and self.rms_db > self.SILENZIO_IN_DB:
            want = max(self.MIN_DB, min(self.MAX_DB, self.OBIETTIVO_DB - self.rms_db))
            step = (6.0 if want < self.gain_db else 4.0) * dt
            self.gain_db += max(-step, min(step, want - self.gain_db))
        elif not self.auto:
            self.gain_db = 0.0

    def clip(self, now):
        return now - self.clip_t < 2.0

    def stato(self, now):
        if self.clip(now):
            return "CLIP"
        if self.rms_db <= self.SILENZIO_IN_DB:
            return "silenzio"
        if self.picco_db > -3:
            return "alto"
        if self.rms_db < -40:
            return "basso"
        return "ok"


def _sig(x, soglia, morbido):
    return 1 / (1 + math.exp(-(x - soglia) / morbido))


def _tra(x, a, b, morbido):
    if x < a:
        return math.exp(-((a - x) / morbido) ** 2)
    if x > b:
        return math.exp(-((x - b) / morbido) ** 2)
    return 1.0
