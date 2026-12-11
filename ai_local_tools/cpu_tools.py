"""Real CPU tools (Pillow/numpy, no OpenCV: the jobs here do not justify
a heavy native dependency) plus clearly-labelled mock stand-ins for
GPU edit tools."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
from .recipes import expand_size

def document_cleanup(img, params):
    img = ImageOps.exif_transpose(img).convert("RGB")
    if params.get("deskew"):
        # Projection-profile deskew: try small angles, keep the one whose
        # dark-pixel rows are most concentrated. Bounded and deterministic.
        small = img.convert("L"); small.thumbnail((480, 480))
        best, best_score = 0.0, -1
        for angle in [a / 2 for a in range(-10, 11)]:
            a = np.asarray(small.rotate(angle, fillcolor=255), dtype=np.float64)
            score = float(((255 - a).sum(axis=1) ** 2).sum())
            if score > best_score: best, best_score = angle, score
        if best: img = img.rotate(best, expand=True, fillcolor=(255, 255, 255))
    if params.get("autocrop"):
        a = np.asarray(img.convert("L")); ys, xs = np.where(a < 235)
        if len(xs):
            pad = 12
            img = img.crop((max(0, xs.min()-pad), max(0, ys.min()-pad),
                            min(img.width, xs.max()+pad+1), min(img.height, ys.max()+pad+1)))
    if params.get("whiten"):
        a = np.asarray(img, dtype=np.float64)
        paper = np.percentile(a.reshape(-1, 3), 96, axis=0); paper[paper < 1] = 255
        img = Image.fromarray(np.clip(a * 255 / paper, 0, 255).astype("uint8"))
    return ImageEnhance.Contrast(img).enhance(float(params.get("contrast", 1.15)))

def convert_image(img, params):
    img = ImageOps.exif_transpose(img)  # bake orientation, then drop EXIF
    edge = int(params.get("longest_edge") or 0)
    if edge and max(img.size) > edge: img.thumbnail((edge, edge), Image.LANCZOS)
    return img

def save_converted(img, dest, params):
    fmt = str(params.get("format", "webp")).lower()
    if fmt in ("jpg", "jpeg"):
        img.convert("RGB").save(dest, "JPEG", quality=int(params.get("quality", 90)))
    elif fmt == "webp":
        img.save(dest, "WEBP", quality=int(params.get("quality", 90)))
    else:
        img.save(dest, "PNG")
    return fmt

def mock_expand(img, params):
    img = img.convert("RGB"); w, h, x, y = expand_size(img.width, img.height, params)
    # Reflect-pad + blur only the new border: a visible mock, not outpainting.
    a = np.pad(np.asarray(img), ((y, h - img.height - y), (x, w - img.width - x), (0, 0)), mode="reflect")
    out = Image.fromarray(a).filter(ImageFilter.GaussianBlur(6)); out.paste(img, (x, y)); return out

def mock_inpaint(img, mask):
    """Diffusion fill from the mask edge inward. Mock only."""
    a = np.asarray(img.convert("RGB"), dtype=np.float64)
    m = np.asarray(mask.convert("L").resize((a.shape[1], a.shape[0]))) > 127
    if not m.any(): raise ValueError("mask is empty; paint over the object first")
    known = ~m; a[m] = a[known].mean(axis=0)
    for _ in range(300):
        avg = (np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1)) / 4
        a[m] = avg[m]
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))

def phash(path, size=8):
    """Average-hash perceptual fingerprint (64 bit)."""
    g = Image.open(path).convert("L").resize((size, size), Image.LANCZOS)
    a = np.asarray(g, dtype=np.float64); bits = (a > a.mean()).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)

def duplicate_groups(assets, threshold=6):
    hashes = []
    for a in assets:
        try: hashes.append((a, phash(a["source_path"])))
        except Exception: pass
    used, groups = set(), []
    for i, (a, h) in enumerate(hashes):
        if i in used: continue
        group = [(a, 0)]
        for j, (b, h2) in enumerate(hashes):
            if j > i and j not in used and bin(h ^ h2).count("1") <= threshold:
                group.append((b, bin(h ^ h2).count("1"))); used.add(j)
        if len(group) > 1: groups.append(group); used.add(i)
    return groups

def contact_sheet(paths_labels, dest, cols=4, thumb=360):
    cols = max(1, min(12, int(cols)))
    rows = math.ceil(len(paths_labels) / cols) or 1
    cell_h = int(thumb * 0.72) + 28
    sheet = Image.new("RGB", (cols * thumb + (cols + 1) * 10, rows * cell_h + 10), (0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    for i, (path, label) in enumerate(paths_labels):
        x, y = 10 + (i % cols) * (thumb + 10), 10 + (i // cols) * cell_h
        im = Image.open(path).convert("RGB"); im.thumbnail((thumb, cell_h - 28), Image.LANCZOS)
        sheet.paste(im, (x, y)); draw.text((x, y + cell_h - 24), str(label)[:52], fill=(230, 230, 230))
    sheet.save(dest, "PNG"); return sheet.size

def batch_rename_plan(assets, pattern="{n:03d}-{stem}"):
    """Plan only: renaming originals is never automatic. Export applies it."""
    import re
    from pathlib import Path
    # Only {n}, {n:0Nd} (N<=6) and {stem}: str.format on caller text would
    # otherwise reach attributes ({stem.__class__}) and giant paddings.
    for field in re.findall(r"\{([^{}]*)\}", pattern):
        if not re.fullmatch(r"n(:0[1-6]d)?|stem", field):
            raise ValueError(f"bad rename field {{{field}}}; use {{n}}, {{n:03d}}, {{stem}}")
    if len(pattern) > 120 or "/" in pattern or "\\" in pattern:
        raise ValueError("rename pattern must be a plain filename, 120 chars max")
    return [{"asset_id": a["id"], "from": a["rel_path"],
             "to": pattern.format(n=i + 1, stem=Path(a["rel_path"]).stem) + Path(a["rel_path"]).suffix}
            for i, a in enumerate(assets)]
