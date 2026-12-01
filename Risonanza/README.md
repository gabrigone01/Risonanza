# Risonanza: luci che seguono la musica

Fratello di [Chiaroscuro](https://github.com/gabrigone01/ChiaroScuro) (che ascolta un pianoforte MIDI): **Risonanza ascolta un flusso
audio** (scheda audio, uno o due ingressi) e adatta le luci a *qualsiasi* musica: dance, rock, pop, hip hop, jazz,
liscio, classica, ballate. Riconosce lo **stile**, l'**energia** del momento (strofa, ritornello, break, drop) e il
**battito**, e muove una fila di fari con **giochi di luce sempre diversi**. QLC+ 4 lavora nascosto e manda il DMX.

```
mixer / console DJ ──audio──▶ scheda audio ──▶ Risonanza ──Web API──▶ QLC+ 4 (nascosto) ──DMX──▶ fari
                                                  │
                                                  ├──▶ http://localhost:8090          controller (palco, spettro, battito, comandi)
                                                  └──▶ http://localhost:8090/config   fari, scheda audio, brani di prova
```

Stato (2026-12-01): **versione 0.2.0** (riconoscimento del genere anche da bassi, voce e strumenti). Repository
[gabrigone01/Risonanza](https://github.com/gabrigone01/Risonanza); pacchetti per macOS, Windows e Linux nelle
[Release](https://github.com/gabrigone01/Risonanza/releases/latest). Collaudata su macOS con QLC+ 4.14.4 usando
brani della libreria dell'utente come ingresso ("Prova con un brano"); da provare con la scheda audio e i fari veri.

---

## Come riconosce la musica (`risonanza/analyzer.py`)
Due velocità, come servono alle luci:

| Cosa | Come | Ritardo |
|---|---|---|
| **Cassa** (impulso di luce), **accenti** (lampi) | salto di energia nei bassi / flusso spettrale, soglie adattive | ~10–20 ms |
| **Battito** | autocorrelazione del flusso (6 s), fase sulle ultime 4 battute, previsto e inviato **45 ms in anticipo** (latenza QLC+ misurata: ~15 ms); errori d'ottava filtrati per 4 s | 2,5 s per agganciarsi |
| **Stile** | **YAMNet** (rete di Google, Apache 2.0, in numpy puro: 2 ms a inferenza) su 1 s di audio ogni 0,5 s, generi AudioSet → 7 stili, più **voce e strumenti** (sotto), corretto da batteria/BPM e dai **bassi** misurati | primo stile in 2–3 s; cambio in ~2 s con isteresi |
| **Bassi** | FFT lunga (~5 Hz di risoluzione) ogni 50 ms, sugli ultimi 8 s: peso dei bassi sul totale, quota di **sub-basso** (<60 Hz), **note del basso al secondo** | ~2 s |
| **Voce, strumenti** | classi di YAMNet: canto, rap, coro; chitarra elettrica/acustica, piano, organo, archi, fiati, fisarmonica, contrabbasso, synth | come lo stile |
| **Energia** calmo / medio / pieno | volume **prima dell'autogain** (che appiattirebbe strofa e ritornello) su 0,6 s, ogni 0,1 s, rispetto all'ultimo minuto; un **salto di volume** ≥ 5 dB (ritornello → strofa) cambia subito; senza cassa = break; ogni livello resta almeno 2,5 s salvo salti e drop | salto ~0,5 s (prima 2–2,5 s); altri cambi 0,8 s nel pop, 1,2 s negli altri |
| **Rullante**, **colpi**, **fill** | rullante = attacco insieme in 150–400 Hz e 1–5 kHz; colpi = attacchi in 50–5000 Hz (cassa, rullante, tom, senza i piatti); fill = colpi ≥ 3 nell'ultimo battito e 1,8× più fitti del groove degli ultimi 8 s, con batteria vera; "dopo fill" = l'1 della battuta in cui il fill sfocia | ~10 ms; fill dopo ⅓ di battito |
| **Drop** | dal calmo al pieno con la cassa che rientra | immediato |
| **Carattere** | classi *Happy/Exciting* contro *Sad/Tender/Scary/Angry* di YAMNet → tavolozza luminosa o intensa | primi 12 s del brano |

Cosa dicono bassi, voce e strumenti (misurato su brani veri, `scripts/valuta_stili.py`):
- **note del basso al secondo**: 1–3 nelle ballate e nella classica, 5–8 in pop/rock, 9–12 nella dance (basso in levare
  tra le casse). È il segno più affidabile di una **ballata**, perché non sbaglia d'ottava come il BPM (Perfect e All of Me
  venivano letti a 128 BPM e presi per Pop). Basso lento + carattere tenero → Lento (un valzer o un liscio hanno anche
  loro il basso lento, ma sono allegri: restano Acustico).
- **sub-basso**: 0,4–0,6 nelle produzioni elettroniche e urban (808, cassa sintetica), quasi zero negli strumenti
  acustici → spinge Dance/Urban, frena Classica/Acustico. Basso pesante + sub + 70–100 BPM (o il doppio) → hip hop.
- **voce**: il canto (non un coro) dice "canzone", non classica; il **rap** è il segno più chiaro dell'hip hop; il coro
  sostiene la classica. **Piano con voce** → canzone/ballata, **piano solo** → classica.
- **strumenti**: chitarra elettrica → Rock; archi → Classica; fisarmonica, fiati, contrabbasso → Acustico; synth → Dance/Urban.

Nella pagina, sotto *Cosa sento*, si legge cosa l'analisi sente: es. «Bassi: pesanti, sub profondo, note veloci ·
Voce: rap · Strumenti: synth» (anche nel log a ogni cambio di stile).

Verifica (2026-12-01, 34 brani della libreria, 90 s ciascuno): **28/34** riconosciuti (prima 21/34; sugli 8 brani
aggiunti dopo la taratura 6/8). Restano difficili: le basi solo pianoforte di canzoni pop (Calcutta, Lucio Corsi:
→ Classica; con la voce dal vivo diventano canzone), una base rap senza voce a 82 BPM (Pop/Urban quasi alla pari),
A thousand years (Classica/Lento alla pari), O Holy Night (Pop).

Stili: **Attesa** (silenzio), **Classica** (orchestra, piano, colonne sonore), **Lento** (ballate), **Acustico** (jazz,
swing, folk, liscio), **Pop**, **Rock**, **Urban** (hip hop, R&B, reggaeton, latino), **Dance** (house, techno, EDM, disco).
Nel break di un brano ritmato lo stile non cambia (fino a 30 s). CPU: ~1,5 % di un core.


## Giochi di luce (`risonanza/giochi.py`)
I colori non sono chaser fissi: il ponte decide passo dopo passo il colore di ogni faro e accende in QLC+ le
**tessere** (una scena per faro × colore × intensità piena/bassa × dissolvenza 0/180/700/2200 ms).
- **24 giochi**: scorre, alterna, specchio, riempi, sfumatura, respiro, scintille, solista, supercar, gruppi, ondata,
  incontro, esplosione, scacchiera, unisono, colpo e buio, due mondi (appesi contro terra), contatore di battuta,
  casuale, pioggia, inseguimento, marea, lucciole, coppie.
- Ogni gioco ha **parametri casuali** (verso, ordine dei fari, gruppi, densità, bianco o colore, scia, fondo) e una
  **suddivisione** del battito (½, 1, 2, 4, 8 battiti) e una dissolvenza scelte secondo l'energia.
- **Cambia da solo** a ogni frase (8–32 battute, regolabile), a ogni cambio di energia e sui drop, evitando gli ultimi
  usati; ogni stile preferisce certi giochi (es. Rock: unisono, colpo e buio, solista; Classica: sfumatura, marea, lucciole).
- Dalla pagina: **⟳ Cambia** (tasto L), **Fissa** un gioco, **Cambia ogni** 4/8/16/32 battute.

**Tavolozze**: 46 colori (tutto il cerchio a passi di ~15°, pastelli, profondi, tre bianchi); **4 tavolozze per stile**
(2 luminose + 2 intense, es. Dance: Neon, Arcobaleno, Laser, Inferno), alternate a ogni brano nuovo; dalla pagina si
può fissarne una. **Strobo**: una battuta sul **drop** (dance, urban, pop), due battiti ogni 8 battute nel pieno della
dance, colpi sugli accenti negli **assoli rock** più spinti; lampi sugli accenti nel pieno.
**Dinamica**: gran master = luminosità × luce che segue la musica (pieno durante lampi e strobo). La luce pulsa su
cassa e rullante secondo lo stile: **Rock** un colpetto di luce su ogni cassa e rullante (scuro tra i colpi), Dance e
Urban forte, Pop leggero, **Lento** quasi niente (respira col volume).

**Batteria e fill**: durante un fill il gioco avanza **a ogni colpo** (la luce suona il fill); nel Rock (e nel pieno di
Dance/Urban) il fill è **strobo** finché dura; sull'1 dopo il fill si **cambia gioco** (lampo nel Rock e nel Pop).

**Calma dove serve**: Lento e Classica fanno un passo ogni 4–16 battiti (raddoppiato se il tempo è letto doppio), Pop
ogni 1–8, con dissolvenze più morbide; nei lenti l'energia cambia solo passo e dissolvenza, non il gioco. Negli altri
stili un cambio d'energia cambia gioco solo se quello in corso dura da almeno 4 battute.

## QLC+ (`risonanza/generator.py` → `Risonanza.qxw`)
- 8 stili × 3 livelli: movimento delle teste (EFX entro i limiti, come in Chiaroscuro) + gobo/prismi.
- Tessere di colore (≈ 3000 scene con 10 fari), 24 colori fissi (2 pagine), 6 momenti (Benvenuto, Pausa, Discorso,
  Applauso, Gran finale, Sipario), interruttori AUTO STILE [A], LUCE SEGUE LA MUSICA [S], COLORI SUL BATTITO [D],
  LAMPI E DROP [H], sensibilità, luminosità, lampo/strobo/blackout/stop. VC 1280×700 in tema grafite.
- Web API di QLC+ sulla porta **9997** (Chiaroscuro usa 9999), pagina su **8090** (Chiaroscuro 8088).

## Uso dai sorgenti
```bash
./Risonanza/avvia.command                     # finestra dell'app (crea build/venv con numpy + sounddevice se manca)
Risonanza/build/venv/bin/python -m risonanza --cli --scheda "Minifuse" --canali 1,2
Risonanza/build/venv/bin/python -m risonanza --lista          # schede audio
Risonanza/build/venv/bin/python Risonanza/scripts/prova_audio.py [brano.mp3 ...]   # verifica offline
Risonanza/build/venv/bin/python Risonanza/scripts/valuta_stili.py [-v] [-k nome]   # stile su 34 brani veri (prima/dopo ogni ritocco)
python3 ../_tools/audio_in.py "Minifuse" 1,2                   # livello di un ingresso (VU in terminale)
```
**Audio interno del Mac** (prima voce della lista schede, macOS 14.2+): ascolta tutto ciò che suona sul computer
(Spotify, YouTube, Music, DJ software) con un *process tap* di Core Audio, senza BlackHole; non toglie l'audio alle casse
e non dipende dal volume di sistema. Programmino `_tools/macos_tap.swift`, compilato da solo con `swiftc` la prima volta
(cache in `~/Library/Caches/ProgettiQlc/`).

**Sotto la fila dei fari** (pagina delle luci): *Adesso* (stile, energia, gioco in corso, battito con i 4 tempi e
BPM, colori della tavolozza); *cascata dei giochi* (sotto ogni faro scorre la storia dei suoi colori: si vede il disegno
del gioco); *il brano* (ultimi 90 s: energia relativa colorata per stile, fascia del livello, strobo, DROP e cambi di
gioco con il nome) e lo spettro.

**Ingresso** (in cima alla pagina delle luci): misura PRIMA del guadagno — barra RMS, segno del picco (scala −60…0 dBFS,
giallo da −18, rosso da −6), spia **CLIP** (campioni a fondo scala negli ultimi 2 s, con numero di episodi; clic per
azzerare), stato (silenzio / basso / ok / alto / CLIPPA). **Autogain** (attivo di default): porta l'RMS verso −18 dBFS,
scende di 6 dB/s e risale di 4 dB/s, fermo nel silenzio, tra −12 e +40 dB; la Sensibilità è un ritocco a mano ±12 dB.
Il guadagno serve solo all'analisi: se l'ingresso clippa, va abbassata la sorgente (mixer, volume dell'app).

Impostazioni → **Ingresso audio**: scheda e ingressi (mono o coppia stereo), con VU. **Prova con un brano**: carica
un file (mp3/wav/m4a…) e Play; le luci lo ascoltano (e lo si sente, se spuntato) al posto della scheda.
Su macOS al primo avvio il sistema chiede il permesso del **microfono** (serve per qualsiasi ingresso audio).

## Struttura
```
Risonanza/
├── risonanza/
│   ├── analyzer.py     # audio -> stile, energia, battito, colpi, drop, tavolozza (soglie in cima)
│   ├── yamnet.py       # rete YAMNet in numpy; pesi in modelli/yamnet.npz (7 MB, float16)
│   ├── giochi.py       # motore dei giochi di luce
│   ├── bridge.py       # audio + analisi + QLC+ + pagina (stesse classi di chiaroscuro/bridge.py)
│   ├── generator.py    # rig.json -> Risonanza.qxw: STILI (tavolozze), MOVES, LOOKS, tessere, MOMENTI, FISSI
│   ├── simulator.py    # brani sintetici, lettura file audio, prova in tempo reale (Player)
│   ├── gui.py, paths.py, ui/ (luci.html, config.html), default/
├── app/                # build.py (PyInstaller + numpy/sounddevice + permesso microfono), icon.py, windows/, linux/
├── scripts/            # genera_risonanza.py, prova_audio.py, valuta_stili.py, converti_yamnet.py (h5 -> npz)
```
Moduli della root: `_tools/audio_in.py` (scheda audio, nuovo), `qxf.py`, `qlc_ws.py`.

## Unione futura con Chiaroscuro
Le due app hanno la stessa ossatura (QlcProcess, Console, App, Web, Bridge; stessa pagina /config dei fari;
stesso `Analizzatore.tick(now) -> (mood, luce, colpi)`). Per unirle: un solo Bridge con due sorgenti
(MIDI → analyzer di Chiaroscuro, audio → questo), il motore dei giochi e le tessere in comune (Chiaroscuro può usarle
al posto dei chaser fissi), e nella pagina la scelta della sorgente. Le parti già comuni stanno in `_tools/`.

## Da fare
- Provare con la scheda audio vera (es. Minifuse) e i fari veri; tarare `SILENZIO_DB`, sensibilità e anticipo del battito.
- Più dati veri di rock e hip hop (con la voce) per tarare i pesi tra YAMNet, voce/strumenti, bassi e ritmo
  (`_punteggi` in analyzer.py); aggiungerli a `BRANI` in `scripts/valuta_stili.py`.
- Build dell'app (`python3 Risonanza/app/build.py`) e prova su Windows/Linux.

## Crediti
YAMNet: © Google, [tensorflow/models](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet),
licenza Apache 2.0 (pesi convertiti in `risonanza/modelli/yamnet.npz`).
