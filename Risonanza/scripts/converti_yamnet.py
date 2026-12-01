#!/usr/bin/env python3
"""Converte i pesi originali di YAMNet (Keras .h5, Google, licenza Apache 2.0) nel file compatto usato da Risonanza:
risonanza/modelli/yamnet.npz (float16, batch-norm già fuse nei pesi delle convoluzioni) + nomi delle classi.

Serve solo una volta (il .npz è già nei sorgenti). Richiede h5py:
    curl -LO https://storage.googleapis.com/audioset/yamnet.h5
    curl -LO https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv
    python3 Risonanza/scripts/converti_yamnet.py yamnet.h5 yamnet_class_map.csv
"""
import csv
import os
import sys

import h5py
import numpy as np

EPS = 1e-4     # batchnorm_epsilon di YAMNet
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "risonanza", "modelli", "yamnet.npz"))


def main(h5, csv_path):
    f = h5py.File(h5, "r")

    def g(name):
        return np.array(f[name])

    out = {}
    for i in range(1, 15):
        L = f"layer{i}"
        parts = ["conv"] if i == 1 else ["depthwise_conv", "pointwise_conv"]
        for p in parts:
            kname = {"conv": "kernel", "depthwise_conv": "depthwise_kernel", "pointwise_conv": "kernel"}[p]
            k = g(f"{L}/{p}/{L}/{p}/{kname}:0")
            bn = f"{L}/{p}/bn/{L}/{p}/bn/"
            beta, mean, var = g(bn + "beta:0"), g(bn + "moving_mean:0"), g(bn + "moving_variance:0")
            s = 1.0 / np.sqrt(var + EPS)            # BN senza scala: y = (x - mean) * s + beta
            if p == "depthwise_conv":
                k = k[:, :, :, 0] * s                # (3, 3, C)
            else:
                k = k * s                            # (kh, kw, cin, cout): scala sull'uscita
            out[f"{L}_{p}_w"] = k.astype(np.float16)
            out[f"{L}_{p}_b"] = (beta - mean * s).astype(np.float32)
    out["logits_w"] = g("logits/logits/kernel:0").astype(np.float16)
    out["logits_b"] = g("logits/logits/bias:0").astype(np.float32)
    with open(csv_path, encoding="utf-8") as fh:
        r = csv.reader(fh)
        next(r)
        out["classi"] = np.array([row[2] for row in r])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    np.savez_compressed(OUT, **out)
    print(f"Scritto {OUT} ({os.path.getsize(OUT) / 1e6:.1f} MB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
