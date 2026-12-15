"""
rof_handler.py - thay thế /handler.py của worker-comfyui (file gốc được đổi tên thành /handler_orig.py).

Mục đích: web chỉ cần gửi prompt, endpoint tự dựng workflow ComfyUI từ model có sẵn trong worker.

Input được nhận:
  {"prompt": "...", "negative_prompt": "...", "seed": 123, "size": "pixel64"|"default",
   "image": "<base64, không có tiền tố data:>"}      # image = img2img (tuỳ chọn)
  {"workflow": {...}, "images": [...]}                # có workflow -> chuyển thẳng cho worker gốc

Cấu hình bằng biến môi trường của endpoint (đều tuỳ chọn):
  CHECKPOINT_NAME   tên file checkpoint (mặc định: file đầu tiên trong models/checkpoints)
  LORA_STACK        "ten_file[:do_manh], ..." (mặc định: dùng TẤT CẢ LoRA có trong models/loras)
  LORA_STRENGTH     độ mạnh mặc định của LoRA (1.0)
  PROMPT_PREFIX     chuỗi ghép vào đầu prompt (vd: "pixel art, game sprite, ") - nơi đặt từ kích hoạt LoRA
  NEGATIVE_PREFIX   chuỗi ghép vào đầu negative prompt
  DEFAULT_SIZE      "pixel64" hoặc "default" (mặc định "default" = ảnh gốc 1024x1024)
  PIXEL_SIZE        cạnh ảnh đầu ra khi pixel (64)
  PIXEL_SOURCE_SIZE kích thước ảnh nguồn khi pixel (1024; bội số của 64, 512-1536)
  PIXEL_SCALE_METHOD nearest-exact | bilinear | area | bicubic | lanczos
  STEPS, CFG, SAMPLER, SCHEDULER, IMG2IMG_DENOISE
"""
import importlib.util
import os
import random
import re
import sys

ORIG_PATH = os.environ.get("ROF_ORIG_HANDLER", "/handler_orig.py")
MODEL_ROOTS = [p for p in os.environ.get("ROF_MODEL_ROOTS", "/runpod-volume/models:/comfyui/models").split(":") if p]
MODEL_EXTS = (".safetensors", ".ckpt", ".pt", ".pth")
REF_NAME = "input.png"
SCALE_METHODS = ("nearest-exact", "bilinear", "area", "bicubic", "lanczos")

_orig = None


def _load_orig():
    """Nạp handler gốc của worker-comfyui như một module (không khởi động server)."""
    global _orig
    if _orig is None:
        spec = importlib.util.spec_from_file_location("comfy_handler", ORIG_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["comfy_handler"] = mod
        spec.loader.exec_module(mod)
        _orig = mod
    return _orig


def _env_num(name, default, lo, hi, cast=float):
    try:
        v = cast(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default
    return min(hi, max(lo, v))


def _list_models(folder):
    seen = []
    for root in MODEL_ROOTS:
        d = os.path.join(root, folder)
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.lower().endswith(MODEL_EXTS) and f not in seen:
                    seen.append(f)
    return seen


def _match(name, files):
    """Khớp tên chính xác, không phân biệt hoa thường, hoặc chứa chuỗi con."""
    if name in files:
        return name
    low = name.lower()
    for f in files:
        if f.lower() == low:
            return f
    for f in files:
        if low in f.lower():
            return f
    return None


def _pick_checkpoint():
    files = _list_models("checkpoints")
    want = os.environ.get("CHECKPOINT_NAME", "").strip()
    if want:
        m = _match(want, files)
        if not m:
            raise ValueError(f"CHECKPOINT_NAME='{want}' không có trong models/checkpoints. Có: {files}")
        return m
    if not files:
        raise ValueError("Không có checkpoint nào trong models/checkpoints (kiểm tra biến CHECKPOINTS và log '[rof]').")
    if len(files) > 1:
        print(f"rof-handler - có {len(files)} checkpoint, dùng '{files[0]}'. Đặt CHECKPOINT_NAME để chọn.")
    return files[0]


def _parse_lora_item(item):
    name, strength = item.strip(), None
    i = item.rfind(":")
    if i > 0:
        tail = item[i + 1:].strip()
        if tail == "":
            name = item[:i].strip()
        else:
            try:
                strength = float(tail)
                name = item[:i].strip()
            except ValueError:
                pass
    return name, strength


def _lora_stack():
    files = _list_models("loras")
    default = _env_num("LORA_STRENGTH", 1.0, 0.0, 2.0)
    raw = os.environ.get("LORA_STACK", "").strip()
    if not raw:
        return [(f, default) for f in files]  # không cấu hình: dùng mọi LoRA có sẵn
    out = []
    for item in re.split(r"[,\n]", raw):
        if not item.strip():
            continue
        name, strength = _parse_lora_item(item)
        m = _match(name, files)
        if not m:
            raise ValueError(f"LoRA '{name}' không có trong models/loras. Có: {files}")
        out.append((m, min(2.0, max(0.0, default if strength is None else strength))))
    return out


def _join(prefix, text):
    parts = [p.strip().rstrip(",").strip() for p in (prefix, text) if p and p.strip()]
    return ", ".join(p for p in parts if p)


def _is_pixel(size):
    return str(size).strip().lower() in ("pixel64", "pixel", "64", "64x64")


def build_workflow(inp):
    prompt = str(inp.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Thiếu 'prompt'")

    try:
        seed = int(inp["seed"]) if inp.get("seed") not in (None, "") else random.randint(0, 4294967295)
    except (TypeError, ValueError):
        seed = random.randint(0, 4294967295)

    pixel = _is_pixel(inp.get("size") or os.environ.get("DEFAULT_SIZE", "default"))
    image_b64 = inp.get("image")
    if isinstance(image_b64, str) and image_b64.startswith("data:"):
        image_b64 = image_b64.split(",", 1)[-1]
    has_ref = bool(image_b64)

    wf = {"4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _pick_checkpoint()}}}

    # Chuỗi LoRA: checkpoint -> LoRA 1 -> LoRA 2 -> ... (id node bắt đầu từ 20)
    model_ref, clip_ref = ["4", 0], ["4", 1]
    for i, (lora, strength) in enumerate(_lora_stack()):
        nid = str(20 + i)
        wf[nid] = {"class_type": "LoraLoader", "inputs": {
            "model": model_ref, "clip": clip_ref, "lora_name": lora,
            "strength_model": strength, "strength_clip": strength}}
        model_ref, clip_ref = [nid, 0], [nid, 1]

    pos = _join(os.environ.get("PROMPT_PREFIX"), prompt)
    neg = _join(os.environ.get("NEGATIVE_PREFIX"), str(inp.get("negative_prompt") or ""))
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": clip_ref}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": clip_ref}}
    wf["3"] = {"class_type": "KSampler", "inputs": {
        "seed": seed,
        "steps": _env_num("STEPS", 25, 1, 150, int),
        "cfg": _env_num("CFG", 7.0, 1.0, 30.0),
        "sampler_name": os.environ.get("SAMPLER", "euler"),
        "scheduler": os.environ.get("SCHEDULER", "normal"),
        "denoise": _env_num("IMG2IMG_DENOISE", 0.65, 0.05, 1.0) if has_ref else 1,
        "model": model_ref, "positive": ["6", 0], "negative": ["7", 0],
        "latent_image": ["11", 0] if has_ref else ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}

    images = None
    if has_ref:
        wf["10"] = {"class_type": "LoadImage", "inputs": {"image": REF_NAME}}
        wf["11"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["10", 0], "vae": ["4", 2]}}
        images = [{"name": REF_NAME, "image": image_b64}]
    else:
        side = int(_env_num("PIXEL_SOURCE_SIZE", 1024, 512, 1536, int)) if pixel else 1024
        side -= side % 64
        wf["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": side, "height": side, "batch_size": 1}}

    save_from = ["8", 0]
    if pixel:  # hạ về pixel ngay trong workflow -> ảnh trả về rất nhỏ
        method = os.environ.get("PIXEL_SCALE_METHOD", "nearest-exact")
        px = int(_env_num("PIXEL_SIZE", 64, 16, 256, int))
        wf["12"] = {"class_type": "ImageScale", "inputs": {
            "image": ["8", 0], "upscale_method": method if method in SCALE_METHODS else "nearest-exact",
            "width": px, "height": px, "crop": "disabled"}}
        save_from = ["12", 0]
    wf["9"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "rof_px" if pixel else "rof", "images": save_from}}
    return wf, images, seed


def handler(job):
    inp = job.get("input") or {}
    if isinstance(inp, dict) and "workflow" not in inp and inp.get("prompt") is not None:
        try:
            wf, images, seed = build_workflow(inp)
        except ValueError as e:
            return {"error": str(e)}
        new_input = {"workflow": wf}
        if images:
            new_input["images"] = images
        res = _load_orig().handler({**job, "input": new_input})
        if isinstance(res, dict) and "error" not in res:
            res.setdefault("seed", seed)
        return res
    return _load_orig().handler(job)  # có sẵn workflow (hoặc input lạ): để worker gốc xử lý


if __name__ == "__main__":
    import runpod
    print("rof-handler - Starting handler (prompt mode + workflow passthrough)...")
    runpod.serverless.start({"handler": handler})
