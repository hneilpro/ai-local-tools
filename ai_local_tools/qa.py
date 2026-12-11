import math
import numpy as np
from PIL import Image

def metrics(original, output):
    a = Image.open(original).convert("RGB"); b_img = Image.open(output)
    has_alpha = b_img.mode in ("RGBA", "LA") or "transparency" in b_img.info
    b = b_img.convert("RGB")
    out = {"width": b.width, "height": b.height, "has_alpha": bool(has_alpha)}
    if has_alpha:
        alpha = np.asarray(b_img.convert("RGBA"))[:, :, 3]
        out["transparent_pct"] = round(float((alpha < 16).mean() * 100), 2)
    if a.size == b.size:
        x, y = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
        d = x - y; mse = float((d ** 2).mean())
        out["mean_delta"] = round(float(np.abs(d).mean()), 3)
        out["mean_shift"] = round(float(y.mean() - x.mean()), 3)  # relight signal
        out["psnr"] = 99.0 if mse == 0 else round(20 * math.log10(255 / math.sqrt(mse)), 2)
        # global SSIM (single window): a similarity signal, not windowed SSIM
        mx, my = x.mean(), y.mean(); vx, vy = x.var(), y.var()
        cov = float(((x - mx) * (y - my)).mean()); c1, c2 = 6.5025, 58.5225
        out["ssim_global"] = round(float((2*mx*my+c1)*(2*cov+c2)/((mx**2+my**2+c1)*(vx+vy+c2))), 4)
        out["unchanged_pct"] = round(float((np.abs(d).max(axis=2) <= 2).mean() * 100), 2)
    out["verdict"] = "flag" if abs(out.get("mean_shift", 0)) > 8 or out.get("mean_delta", 0) > 25 else "ok"
    return out

def flicker(paths):
    """Mean-brightness jumps between consecutive outputs."""
    means = []
    for p in paths:
        means.append(float(np.asarray(Image.open(p).convert("L"), dtype=np.float64).mean()))
    return [{"index": i, "jump": round(abs(means[i] - means[i-1]), 2)}
            for i in range(1, len(means)) if abs(means[i] - means[i-1]) > 6]
