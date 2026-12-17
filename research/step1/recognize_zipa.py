"""Sound recognizer #3: ZIPA small (CR-CTC, 500k; Zhu et al., ACL 2025; CC BY 4.0).
~64M parameters, 70 MB int8 ONNX: about 4x smaller than wav2vec2-XLSR-53.
Input: 80-band Kaldi fbank (lhotse, dither 0, snip_edges False). Output: one of
127 IPA characters per ~20 ms output frame (measured: 196 frames per 4 s).
Usage: python recognize_zipa.py AUDIO.wav MODEL.onnx TOKENS.txt OUT.json"""
import json
import sys
import time

import numpy as np
import onnxruntime as ort
import soundfile as sf
import torch
from lhotse.features.kaldi.extractors import Fbank, FbankConfig



def load_tokens(path):
    out = {}
    for line in open(path, encoding='utf8'):
        parts = line.split()
        if len(parts) == 2:
            out[int(parts[1])] = parts[0]
    return out


def recognize(audio_path, model_path, tokens_path, chunk_s=20, threads=2):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    sess = ort.InferenceSession(model_path, opts, providers=['CPUExecutionProvider'])
    vocab = load_tokens(tokens_path)
    fbank = Fbank(FbankConfig(num_filters=80, dither=0.0, snip_edges=False))
    audio, sr = sf.read(audio_path, dtype='float32')
    assert sr == 16000
    phones, t_model = [], 0.0
    for off in range(0, len(audio), chunk_s * sr):
        piece = audio[off:off + chunk_s * sr]
        if len(piece) < sr // 4:
            break
        feats = fbank.extract(piece, 16000)[None].astype(np.float32)
        t0 = time.time()
        lp = sess.run(None, {'x': feats, 'x_lens': np.array([feats.shape[1]], dtype=np.int64)})[0][0]
        t_model += time.time() - t0
        frame_s = len(piece) / sr / lp.shape[0]   # ~0.02 s
        last = -1
        for i, k in enumerate(lp.argmax(-1)):
            if k != last and k != 0:
                tok = vocab.get(int(k), '')
                if tok and tok not in ('<sos/eos>', '<unk>', '▁'):
                    phones.append((off / sr + i * frame_s, tok))
            last = k
    return phones, t_model, len(audio) / sr


if __name__ == '__main__':
    audio, model, tokens, out = sys.argv[1:5]
    phones, t, dur = recognize(audio, model, tokens)
    json.dump(phones, open(out, 'w'), ensure_ascii=False)
    print(f'{len(phones)} sounds, {len(phones) / dur:.1f}/s; model time {t:.0f} s for {dur / 60:.0f} min '
          f'= {t / dur * 4:.2f} s per 4 s of audio (2 threads)')
