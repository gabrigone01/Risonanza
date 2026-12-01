"""YAMNet (Google, licenza Apache 2.0) in solo numpy: riconosce 521 classi di suoni di AudioSet, tra cui i generi
musicali (Rock, Hip hop, House, Techno, Classical, Jazz, Disco, ...) e il carattere (Happy, Sad, Tender, Exciting,
Angry, Scary music). Ascolta 0,96 s di audio a 16 kHz; un'inferenza costa pochi millisecondi.

Pesi in modelli/yamnet.npz (convertiti da scripts/converti_yamnet.py, batch-norm già fuse).
Architettura: https://github.com/tensorflow/models/tree/master/research/audioset/yamnet

    y = YAMNet(); prob = y.classifica(audio_16k_mono)   # vettore di 521 probabilità (sigmoide)
"""
import os

import numpy as np

SR = 16000
WIN, HOP, NFFT = 400, 160, 512          # 25 ms, 10 ms
MEL, FMIN, FMAX = 64, 125.0, 7500.0
PATCH = 96                              # frame per patch (0,96 s)
N_CAMPIONI = WIN + HOP * (PATCH - 1)    # 15600 campioni = 0,975 s
DEFS = [(2, 32)] + [(1, 64), (2, 128), (1, 128), (2, 256), (1, 256), (2, 512)] + [(1, 512)] * 5 + [(2, 1024), (1, 1024)]
PESI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelli", "yamnet.npz")


def _mel_matrix():
    """Come tf.signal.linear_to_mel_weight_matrix (scala mel HTK, bin DC escluso)."""
    mel = lambda f: 1127.0 * np.log1p(np.asarray(f) / 700.0)   # noqa: E731
    nbin = NFFT // 2 + 1
    fr = np.linspace(0.0, SR / 2, nbin)[1:]
    sm = mel(fr)[:, None]
    edges = np.linspace(mel(FMIN), mel(FMAX), MEL + 2)
    lo, ce, hi = edges[:-2], edges[1:-1], edges[2:]
    w = np.maximum(0.0, np.minimum((sm - lo) / (ce - lo), (hi - sm) / (hi - ce)))
    return np.vstack([np.zeros((1, MEL)), w]).astype(np.float32)


def _pad_same(x, stride):
    """Padding 'same' di TensorFlow per kernel 3x3 (x: H, W, C)."""
    H, W = x.shape[:2]
    oh, ow = -(-H // stride), -(-W // stride)
    ph, pw = max((oh - 1) * stride + 3 - H, 0), max((ow - 1) * stride + 3 - W, 0)
    return np.pad(x, ((ph // 2, ph - ph // 2), (pw // 2, pw - pw // 2), (0, 0))), oh, ow


class YAMNet:
    def __init__(self, path=PESI):
        z = np.load(path)
        self.w = {k: (z[k].astype(np.float32) if k != "classi" else z[k]) for k in z.files}
        self.classi = [str(c) for c in self.w.pop("classi")]
        self.melw = _mel_matrix()
        n = np.arange(WIN)
        self.hann = (0.5 - 0.5 * np.cos(2 * np.pi * n / WIN)).astype(np.float32)   # periodica, come TF

    def indice(self, nome):
        return self.classi.index(nome)

    def log_mel(self, x):
        """x: >= 15600 campioni a 16 kHz -> (frame, 64) log-mel."""
        n = 1 + (len(x) - WIN) // HOP
        idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]
        fr = x[idx] * self.hann
        mag = np.abs(np.fft.rfft(fr, NFFT, axis=1)).astype(np.float32)
        return np.log(mag @ self.melw + 0.001)

    def rete(self, patch):
        """patch (96, 64) log-mel -> (probabilità 521, embedding 1024)."""
        w = self.w
        x = patch[:, :, None].astype(np.float32)
        for i, (stride, _) in enumerate(DEFS, start=1):
            L = f"layer{i}"
            if i == 1:                      # convoluzione piena 3x3, 1 -> 32 canali
                xp, oh, ow = _pad_same(x, stride)
                cols = np.stack([xp[dy:dy + stride * oh:stride, dx:dx + stride * ow:stride, 0]
                                 for dy in range(3) for dx in range(3)], axis=-1)     # (oh, ow, 9)
                k = w[f"{L}_conv_w"].reshape(9, -1)
                x = np.maximum(cols @ k + w[f"{L}_conv_b"], 0)
                continue
            # depthwise 3x3
            xp, oh, ow = _pad_same(x, stride)
            k = w[f"{L}_depthwise_conv_w"]
            acc = np.zeros((oh, ow, x.shape[2]), np.float32)
            for dy in range(3):
                for dx in range(3):
                    acc += xp[dy:dy + stride * oh:stride, dx:dx + stride * ow:stride, :] * k[dy, dx]
            x = np.maximum(acc + w[f"{L}_depthwise_conv_b"], 0)
            # pointwise 1x1
            k = w[f"{L}_pointwise_conv_w"][0, 0]
            x = np.maximum(x @ k + w[f"{L}_pointwise_conv_b"], 0)
        emb = x.mean(axis=(0, 1))
        logit = emb @ w["logits_w"] + w["logits_b"]
        return 1 / (1 + np.exp(-np.clip(logit, -40, 40))), emb

    def classifica(self, x16k):
        """Ultimi 0,975 s di audio mono a 16 kHz -> probabilità delle 521 classi."""
        x = np.asarray(x16k, np.float32)[-N_CAMPIONI:]
        if len(x) < N_CAMPIONI:
            x = np.concatenate([np.zeros(N_CAMPIONI - len(x), np.float32), x])
        return self.rete(self.log_mel(x)[:PATCH])[0]
