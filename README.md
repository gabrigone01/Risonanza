# Risonanza

**Luci che seguono la musica.** Risonanza ascolta un flusso audio (scheda audio, uno o due ingressi, oppure l'audio
interno del Mac), riconosce lo **stile** (anche da bassi, voce e strumenti), l'**energia** del momento e il **battito**,
e muove una fila di fari con giochi di luce sempre diversi. QLC+ 4 lavora nascosto e manda il DMX; tutto si comanda
dal browser.

## Scarica
| Sistema | Pacchetto |
|---|---|
| macOS (Apple Silicon) | [Risonanza-macOS-arm64.dmg](https://github.com/gabrigone01/Risonanza/releases/latest/download/Risonanza-macOS-arm64.dmg) → trascina in Applicazioni; la prima volta clic destro → Apri |
| Windows | [Risonanza-Windows-Setup.exe](https://github.com/gabrigone01/Risonanza/releases/latest/download/Risonanza-Windows-Setup.exe) (oppure lo `.zip` portatile nella Release) |
| Linux (x86-64) | [Risonanza-Linux-x64.tar.gz](https://github.com/gabrigone01/Risonanza/releases/latest/download/Risonanza-Linux-x64.tar.gz) → estrai ed esegui `./install.sh` (serve `libportaudio2`) |

Richiede **QLC+ 4** ([qlcplus.org](https://www.qlcplus.org/)).

Documentazione completa: [Risonanza/README.md](Risonanza/README.md). Licenza MIT. YAMNet © Google, Apache 2.0.

## Dai sorgenti
```bash
./Risonanza/avvia.command                 # crea un venv con numpy + sounddevice e apre l'app
python Risonanza/app/build.py             # pacchetto per il sistema corrente (in Risonanza/release/)
```
