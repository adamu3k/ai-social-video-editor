"""Convert KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en to 8-bit ONNX.

Checks at every step that the converted model makes the same decisions as
the original, and that the app's own numpy feature code (ghana_asr.features)
gives the same numbers as transformers. Writes ./out/. Needs ~8 GB RAM, so it
runs on GitHub Actions (.github/workflows/models.yml).
"""
import shutil
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from huggingface_hub import snapshot_download
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoFeatureExtractor, AutoModelForCTC

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ghana_asr  # noqa: E402

REPO = "KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en"
out = Path("out")
out.mkdir(exist_ok=True)
src = Path(snapshot_download(REPO, local_dir="khaya"))

# 1. the app's feature code must match transformers
fe = AutoFeatureExtractor.from_pretrained(src)
rs = np.random.RandomState(1)
audio = (rs.randn(16000 * 7) * 0.05 + 0.2 * np.sin(np.arange(16000 * 7) / 16000 * 2 * np.pi * 220)).astype(np.float32)
ref_f = fe(audio, sampling_rate=16000, return_tensors="np").input_features[0]
diff = np.abs(ref_f - ghana_asr.features(audio)).max()
print("features max diff", diff)
assert diff < 1e-3

# 2. export
model = AutoModelForCTC.from_pretrained(src).eval()
x = rs.randn(1, 500, 160).astype(np.float32)
with torch.no_grad():
    ref = model(input_features=torch.from_numpy(x)).logits.numpy()
Path("fp32").mkdir(exist_ok=True)
torch.onnx.export(model, (torch.from_numpy(x[:, :301]),), "fp32/khaya.onnx",
                  input_names=["input_features"], output_names=["logits"],
                  dynamic_axes={"input_features": {1: "time"}, "logits": {1: "frames"}},
                  opset_version=17, dynamo=False)
del model


def check(path, need):
    s = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    o = s.run(None, {"input_features": x})[0]
    agree = float((o.argmax(-1) == ref.argmax(-1)).mean())
    print(path, "argmax agree", agree, "max diff", float(np.abs(o - ref).max()))
    assert agree >= need, f"{path}: only {agree:.3f} of decisions agree"


check("fp32/khaya.onnx", 0.999)
# 3. shrink to 8-bit weights
quantize_dynamic("fp32/khaya.onnx", str(out / "khaya_int8.onnx"), weight_type=QuantType.QInt8)
check(str(out / "khaya_int8.onnx"), 0.95)
shutil.copy(src / "vocab.json", out / "khaya_vocab.json")
(out / "MODEL-LICENSE.txt").write_text(
    "khaya_int8.onnx is an 8-bit ONNX conversion of KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en\n"
    "(DONDO Southern Ghana multilingual ASR) by Paul Azunre, Naafi Ibrahim, Joel Budu and\n"
    "Lawrence Adu-Gyamfi, Khaya AI. Licensed under Apache-2.0. Paper: arXiv:2607.21540.\n"
    "https://huggingface.co/KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en\n"
    "https://www.apache.org/licenses/LICENSE-2.0\n", encoding="utf-8")
for f in out.iterdir():
    print(f.name, round(f.stat().st_size / 1e6), "MB")
