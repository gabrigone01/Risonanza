// Cattura l'AUDIO INTERNO del Mac (tutto ciò che suona: Spotify, YouTube, Music, ...) con un "process tap" di
// Core Audio (macOS 14.2+), senza driver come BlackHole. Scrive su stdout campioni float32 interleaved e su stderr
// una riga "FORMATO <sr> <canali>" all'avvio. Lo usa _tools/audio_in.py (scheda "Audio interno del Mac").
//
//   swiftc -O _tools/macos_tap.swift -o macos_tap      (lo fa audio_in.py da solo la prima volta)
//   ./macos_tap > audio.raw                            (Ctrl+C per fermare)
//
// La prima volta macOS chiede il permesso "Registrazione audio di sistema" per l'app che lo avvia (Terminale,
// Risonanza): senza permesso arrivano solo zeri.
import CoreAudio
import Foundation

func fail(_ msg: String, _ err: OSStatus) -> Never {
    FileHandle.standardError.write("ERRORE \(msg) (\(err))\n".data(using: .utf8)!)
    exit(1)
}

func getProp<T>(_ obj: AudioObjectID, _ sel: AudioObjectPropertySelector, _ initial: T) -> T {
    var addr = AudioObjectPropertyAddress(mSelector: sel, mScope: kAudioObjectPropertyScopeGlobal,
                                          mElement: kAudioObjectPropertyElementMain)
    var value = initial
    var size = UInt32(MemoryLayout<T>.size)
    let err = AudioObjectGetPropertyData(obj, &addr, 0, nil, &size, &value)
    if err != noErr { fail("lettura proprietà \(sel)", err) }
    return value
}

// 1) tap stereo di tutti i processi (nessuno escluso), che non toglie l'audio alle casse
let desc = CATapDescription(stereoGlobalTapButExcludeProcesses: [])
desc.uuid = UUID()
desc.muteBehavior = .unmuted
desc.isPrivate = true
desc.name = "Risonanza ascolto"
var tapID = AudioObjectID(kAudioObjectUnknown)
var err = AudioHardwareCreateProcessTap(desc, &tapID)
if err != noErr { fail("creazione del tap (serve macOS 14.2+)", err) }

// 2) dispositivo aggregato privato che contiene il tap, agganciato all'uscita di sistema per il clock
let outDev: AudioObjectID = getProp(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultSystemOutputDevice,
                                    AudioObjectID(0))
let outUID: CFString = getProp(outDev, kAudioDevicePropertyDeviceUID, "" as CFString)
let aggDesc: [String: Any] = [
    kAudioAggregateDeviceNameKey: "Risonanza-Tap",
    kAudioAggregateDeviceUIDKey: UUID().uuidString,
    kAudioAggregateDeviceMainSubDeviceKey: outUID as String,
    kAudioAggregateDeviceIsPrivateKey: true,
    kAudioAggregateDeviceIsStackedKey: false,
    kAudioAggregateDeviceTapAutoStartKey: true,
    kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: outUID as String]],
    kAudioAggregateDeviceTapListKey: [[kAudioSubTapDriftCompensationKey: true,
                                       kAudioSubTapUIDKey: desc.uuid.uuidString]],
]
var aggID = AudioObjectID(kAudioObjectUnknown)
err = AudioHardwareCreateAggregateDevice(aggDesc as CFDictionary, &aggID)
if err != noErr { fail("creazione del dispositivo aggregato", err) }

var fmt: AudioStreamBasicDescription = getProp(tapID, kAudioTapPropertyFormat, AudioStreamBasicDescription())
let channels = Int(fmt.mChannelsPerFrame)
FileHandle.standardError.write("FORMATO \(Int(fmt.mSampleRate)) \(channels)\n".data(using: .utf8)!)
setvbuf(stdout, nil, _IOFBF, 1 << 16)

// 3) IOProc: legge i buffer d'ingresso e li scrive su stdout (float32 interleaved)
var procID: AudioDeviceIOProcID?
var scratch = [Float](repeating: 0, count: 8192 * 2)
err = AudioDeviceCreateIOProcIDWithBlock(&procID, aggID, nil) { _, inData, _, _, _ in
    let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inData))
    if abl.count == 1 {                              // già interleaved
        let b = abl[0]
        if let p = b.mData { fwrite(p, 1, Int(b.mDataByteSize), stdout) }
    } else if abl.count > 1 {                        // un buffer per canale: li intreccio
        let n = Int(abl[0].mDataByteSize) / 4
        let ch = abl.count
        if scratch.count < n * ch { scratch = [Float](repeating: 0, count: n * ch) }
        for c in 0..<ch {
            guard let p = abl[c].mData?.assumingMemoryBound(to: Float.self) else { continue }
            for i in 0..<n { scratch[i * ch + c] = p[i] }
        }
        _ = scratch.withUnsafeBufferPointer { fwrite($0.baseAddress, 4, n * ch, stdout) }
    }
    fflush(stdout)
}
if err != noErr { fail("IOProc", err) }
err = AudioDeviceStart(aggID, procID)
if err != noErr { fail("avvio", err) }

// Tap e dispositivo aggregato sono PRIVATI: spariscono da soli quando il processo termina (terminate, Ctrl+C,
// lettore che chiude la pipe -> SIGPIPE). Nessuna gestione dei segnali: il comportamento predefinito basta.
RunLoop.main.run()
