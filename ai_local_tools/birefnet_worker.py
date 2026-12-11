"""Standalone BiRefNet ONNX matte worker. Run by BiRefNetEngine as a
subprocess; requires onnxruntime (GPU build on the target machine).
UNTESTED LIVE: input size, normalisation and output shape follow the
published BiRefNet model cards (1024x1024, ImageNet mean/std, sigmoid
matte) and must be verified in scripts/spike_local_gpu.py before use.
Usage: python -m ai_local_tools.birefnet_worker MODEL.onnx IN MASK.png
"""
import sys
import numpy as np
from PIL import Image

def main():
    model, source, dest = sys.argv[1:4]
    import onnxruntime as ort  # optional dep, subprocess only
    img = Image.open(source).convert("RGB"); size = img.size
    x = np.asarray(img.resize((1024, 1024), Image.BILINEAR), dtype=np.float32) / 255.0
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider")
                 if p in ort.get_available_providers()]
    sess = ort.InferenceSession(model, providers=providers)
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    m = np.squeeze(out).astype(np.float64)
    if m.min() < 0 or m.max() > 1: m = 1 / (1 + np.exp(-m))
    Image.fromarray((np.clip(m, 0, 1) * 255).astype("uint8")).resize(size, Image.BILINEAR).save(dest)

if __name__ == "__main__":
    main()
