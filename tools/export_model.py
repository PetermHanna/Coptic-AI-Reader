"""Get the Coptic sound model for the Android app.

Model: ZIPA small, CR-CTC, noisy-student 700k (Jian Zhu et al., "ZIPA: A family of
efficient models for multilingual phone recognition", ACL 2025),
https://huggingface.co/anyspeech/zipa-small-crctc-ns-700k, licence CC BY-NC-SA 4.0
(free, non-commercial use with attribution). ~64M parameters, 70 MB int8 ONNX.

Chosen over wav2vec2-xlsr-53-espeak (318 MB) after testing on 71 minutes of real
Coptic liturgy (tasbeha.org, timed lines): same following accuracy (55% vs 54-61%
within one line), 4.5x smaller, ~8x faster. See research/step1/README.md.

Writes OUT_DIR/zipa_small_ns.ort (ONNX Runtime mobile format, memory-mapped by the
app) and OUT_DIR/tokens.txt.
Usage: python tools/export_model.py OUT_DIR"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request

REPO = 'anyspeech/zipa-small-crctc-ns-700k'
REVISION = '797523ffb49e31e821a972313813cc4a26d902ef'
FILES = {
    'model.int8.onnx': 'c0a74847edb1224f90a5a1d20c501f81d841439e0692f8e32d1fe6bd94beaa77',
    'tokens.txt': 'f8e042a0c9130532b22d03ec7cae2f75a23fbec70c450c31a8efb51787b2b8fe',
}


def fetch(name, path):
    url = f'https://huggingface.co/{REPO}/resolve/{REVISION}/{name}'
    with urllib.request.urlopen(url, timeout=600) as r, open(path, 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
    digest = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    if digest != FILES[name]:
        raise SystemExit(f'{name}: unexpected checksum {digest}')


def main(out):
    os.makedirs(out, exist_ok=True)
    onnx = os.path.join(out, 'model.int8.onnx')
    fetch('model.int8.onnx', onnx)
    fetch('tokens.txt', os.path.join(out, 'tokens.txt'))
    # mobile format: the app memory-maps it and uses the weights in place
    tmp = os.path.join(out, 'ort_tmp')
    subprocess.run([sys.executable, '-m', 'onnxruntime.tools.convert_onnx_models_to_ort', onnx,
                    '--output_dir', tmp, '--optimization_style', 'Fixed'], check=True)
    shutil.move(glob.glob(os.path.join(tmp, '*.ort'))[0], os.path.join(out, 'zipa_small_ns.ort'))
    shutil.rmtree(tmp)
    os.remove(onnx)
    print('done:', os.path.getsize(os.path.join(out, 'zipa_small_ns.ort')) // 1_000_000, 'MB')


if __name__ == '__main__':
    main(sys.argv[1])
