# Models, licences, and what is unverified

Weights are never bundled or tracked. Verify hashes on download; the spike checks them again.

## SeedVR2 (enhance, upscale) — GPU untested here
ComfyUI native nodes (since v0.28.0), official template graph, as previously proven by the owner on ComfyUI v0.48.0 elsewhere: ResizeImageMaskNode -> SeedVR2Preprocess -> VAEEncode -> SeedVR2Conditioning -> KSampler (1 step, seed 1234, cfg 1, euler/simple) -> VAEDecode -> SeedVR2PostProcessing (lab) -> SaveImage, then Pillow Lanczos to the target size. Files (Comfy-Org/SeedVR2, pinned revision a31b4bb): `seedvr2_3b_int8_convrot.safetensors` (~3.46 GB, sha256 c3dec8bc...a157), `seedvr2_ema_vae_fp16.safetensors` (~0.50 GB, sha256 20678548...ca1). Full hashes in the spike script. SeedVR2 is Apache-2.0. Tiling for very large inputs is not in v1: longest edge over 8192 is refused plainly.

## BiRefNet (background) — GPU untested here
Chosen over RMBG-2.0: BiRefNet code and weights are MIT; RMBG-2.0 weights are CC BY-NC 4.0 (non-commercial, gated). Caveat recorded: BiRefNet training data includes DIS5K, whose dataset terms restrict commercial use of the dataset — the MIT grant covers model and code, not training data. Runs as an ONNX subprocess (onnxruntime), 1024x1024, ImageNet normalisation, so the app never imports torch and no ComfyUI custom node is needed. Full model ~0.9 GB; lite ONNX builds ~0.1-0.25 GB. Exact file, hash, and output shape get pinned in the spike.

## Edit model (expand, object removal, old photo) — template needed
One model class for all three rather than three downloads: FLUX.2 Klein 4B (Apache-2.0, ~12.5 GB in 8-bit ComfyUI files, edits and outpaints). Not the 9B (FLUX Non-Commercial), not research-licence edit models as a default. Node names are never invented in this repo: the spike exports a working graph from the owner's own ComfyUI into a template with `__IMAGE__ __MASK__ __PROMPT__ __PREFIX__` placeholders, referenced from local config.

## Face restore — interface only
GFPGAN itself is Apache-2.0, but that grant excludes listed third-party parts that are NOT permissive: the StyleGAN2 component under NVIDIA terms (non-commercial, research/evaluation) and DFDNet under CC BY-NC-SA 4.0. So GFPGAN is not a commercially clean default either; it stays interface-only here, no weights are bundled, and the licence question must be settled before it is enabled by default. CodeFormer rejected as a default: NTU S-Lab License 1.0, non-commercial. Same template route as the edit tools.

## CPU tools
Document cleanup, convert, duplicates, contact sheets: Pillow/numpy only. OpenCV was not justified for deskew-by-projection, cropping, and hashing.
