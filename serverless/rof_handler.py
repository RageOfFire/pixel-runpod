"""
rof_handler.py - thay thế /handler.py của worker-comfyui (file gốc được đổi tên thành /handler_orig.py).

Mục đích: web chỉ cần gửi prompt (và ảnh mẫu nếu cần), endpoint tự dựng workflow ComfyUI từ model có sẵn.

Input được nhận (tất cả ngoài prompt đều tuỳ chọn):
  {"mode": "generate" | "pose" | "detail" | "duo",
   "prompt": "...", "negative_prompt": "...", "seed": 123,
   "ratio": "1:1"|"3:4"|"4:3"|"2:3"|"3:2"|"9:16"|"16:9",     # bỏ trống = theo ảnh mẫu (duo: 3:2, generate: 1:1)
   "size": "pixel64"|"default",
   "image": "<base64>",       # nhân vật / ảnh gốc (pose, detail, duo)
   "image2": "<base64>",      # nhân vật thứ hai (duo)
   "pose_image": "<base64>",  # ảnh pose tuỳ chọn (pose, duo)
   "pose_is_skeleton": false, # true = pose_image đã là khung xương OpenPose (không cần nhận diện)
   "strength": 0.0-1.0}       # mức thay đổi so với ảnh mẫu (denoise)
  {"workflow": {...}, "images": [...]}                          # có workflow -> chuyển thẳng cho worker gốc
Không có "mode" nhưng có "image" -> coi như "detail" (img2img) như phiên bản trước.

Chế độ "sheet" (animation): cả bộ frame trong MỘT ảnh sprite sheet:
  {"mode": "sheet", "prompt": "...", "image": "<nhân vật>", "pose_sheet": "<lưới pose, mỗi ô một frame>",
   "cols": 4, "rows": 2, "frames": 8, "pose_is_skeleton": true, "strength": 0.8, "size": "pixel64"}
  Endpoint lát nhân vật vào từng ô, img2img + ControlNet OpenPose theo lưới pose (ô trái->phải, trên->dưới).
  pixel64: ảnh trả về có kích thước (cols x 64) x (rows x 64), mỗi ô 64x64. Tối đa 16 ô, mỗi chiều <= 8.

Các chế độ:
  generate  text2img theo tỷ lệ.
  detail    img2img từ ảnh mẫu (mức thay đổi thấp) để thêm/đổi chi tiết.
  pose      img2img từ ảnh nhân vật + ControlNet OpenPose (nếu có pose_image) để đổi tư thế.
  duo       ghép 2 nhân vật cạnh nhau thành một ảnh nền rồi img2img (+ OpenPose nếu có pose_image).
SDXL không "hiểu" ảnh mẫu như model chỉnh ảnh: giữ nhân vật dựa vào mức thay đổi (strength thấp = giữ nhiều,
đổi ít) và LoRA nhân vật. Hãy tăng/giảm strength cho tới khi cân bằng.

Cấu hình bằng biến môi trường của endpoint (đều tuỳ chọn):
  CHECKPOINT_NAME   tên file checkpoint (mặc định: file đầu tiên trong models/checkpoints)
  LORA_STACK        "ten_file[:do_manh], ..." (mặc định: dùng TẤT CẢ LoRA có trong models/loras)
  LORA_STRENGTH     độ mạnh mặc định của LoRA (1.0)
  CONTROLNET_NAME   tên file ControlNet OpenPose (mặc định: file có chữ "openpose" trong models/controlnet)
  CONTROL_STRENGTH  độ mạnh ControlNet (0.9)
  PROMPT_PREFIX     chuỗi ghép vào đầu prompt (vd: "pixel art, game sprite, ") - nơi đặt từ kích hoạt LoRA
  NEGATIVE_PREFIX   chuỗi ghép vào đầu negative prompt
  DEFAULT_SIZE      "pixel64" hoặc "default" (mặc định "default")
  PIXEL_SIZE        cạnh DÀI của ảnh đầu ra khi pixel (64)
  PIXEL_SOURCE_SIZE kích thước ảnh nguồn khi pixel (1024; 512-1536)
  PIXEL_SCALE_METHOD nearest-exact | bilinear | area | bicubic | lanczos
  POSE_STRENGTH, DETAIL_STRENGTH, DUO_STRENGTH, SHEET_STRENGTH   mức thay đổi mặc định (0.75, 0.45, 0.8, 0.8)
  SHEET_PREFIX / SHEET_NEGATIVE   câu mô tả thêm cho chế độ sheet (có mặc định)
  IMG2IMG_DENOISE   mức thay đổi mặc định khi có "image" mà không có "mode" (0.65)
  STEPS, CFG, SAMPLER, SCHEDULER
"""
import base64
import importlib.util
import io
import math
import os
import random
import re
import sys

ORIG_PATH = os.environ.get("ROF_ORIG_HANDLER", "/handler_orig.py")
MODEL_ROOTS = [p for p in os.environ.get("ROF_MODEL_ROOTS", "/runpod-volume/models:/comfyui/models").split(":") if p]
MODEL_EXTS = (".safetensors", ".ckpt", ".pt", ".pth")
REF_NAME = "ref.png"
POSE_NAME = "pose.png"
SCALE_METHODS = ("nearest-exact", "bilinear", "area", "bicubic", "lanczos")
MODES = ("generate", "pose", "detail", "duo", "sheet")
MAX_SHEET_CELLS = 16
MAX_SHEET_SIDE = 8
SHEET_MAX_CANVAS = 1536       # cạnh tối đa của ảnh sheet
SHEET_AREA = 1_300_000        # diện tích mục tiêu của ảnh sheet (~1.3 MP)
# Lưới gợi ý theo số frame (khớp autoGrid trong web: src/lib/imageModes.ts)
AUTO_GRID = {1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (2, 2), 5: (3, 2), 6: (3, 2), 7: (4, 2), 8: (4, 2),
             9: (3, 3), 10: (5, 2), 11: (4, 3), 12: (4, 3), 13: (5, 3), 14: (5, 3), 15: (5, 3), 16: (4, 4)}
MAX_IMAGE_PIXELS = 40_000_000

# Độ phân giải SDXL chuẩn (diện tích ~1 MP) cho từng tỷ lệ. Phải khớp web (src/lib/imageModes.ts).
RATIO_DIMS = {
    "1:1": (1024, 1024), "3:4": (896, 1152), "4:3": (1152, 896),
    "2:3": (832, 1216), "3:2": (1216, 832), "9:16": (768, 1344), "16:9": (1344, 768),
}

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


# ── Tỷ lệ & kích thước ──────────────────────────────────────────────────────────

def _round_to(x, step, lo):
    return max(lo, int(round(x / step)) * step)


def _nearest_ratio(w, h):
    """Tỷ lệ chuẩn gần nhất với ảnh w×h."""
    target = math.log(w / h)

    def nominal(r):  # so theo tỷ lệ danh nghĩa (3:4 = 0.75), không theo kích thước bảng chuẩn
        a, b = (int(x) for x in r.split(":"))
        return math.log(a / b)

    return min(RATIO_DIMS, key=lambda r: abs(nominal(r) - target))


def _resolve_ratio(ratio, mode, ref_size):
    if ratio in RATIO_DIMS:
        return ratio
    if mode == "duo":
        return "3:2"
    if ref_size:
        return _nearest_ratio(*ref_size)
    return "1:1"


def _canvas_dims(ratio, pixel):
    """Kích thước ảnh sinh ra. Khi pixel: co theo PIXEL_SOURCE_SIZE (1024 = nguyên bảng chuẩn)."""
    w, h = RATIO_DIMS[ratio]
    if pixel:
        k = _env_num("PIXEL_SOURCE_SIZE", 1024, 512, 1536, int) / 1024
        w, h = _round_to(w * k, 8, 256), _round_to(h * k, 8, 256)
    return w, h


def _pixel_dims(ratio, long_side):
    """Kích thước ảnh pixel cuối: cạnh dài = long_side, cạnh ngắn theo tỷ lệ danh nghĩa (làm tròn chẵn)."""
    a, b = (int(x) for x in ratio.split(":"))
    if a >= b:
        return long_side, _round_to(long_side * b / a, 2, 2)
    return _round_to(long_side * a / b, 2, 2), long_side


# ── Sprite sheet (animation) ────────────────────────────────────────────────────

def _grid_cell(cols, rows):
    """Cạnh ô (bội số của 64) sao cho cả ảnh sheet ~1.3 MP và mỗi chiều <= 1536. 0 = lưới quá dày."""
    n = cols * rows
    cell = min(512,
               int(math.sqrt(SHEET_AREA / n)) // 64 * 64,
               (SHEET_MAX_CANVAS // cols) // 64 * 64,
               (SHEET_MAX_CANVAS // rows) // 64 * 64)
    return cell if cell >= 128 else 0


def _int_field(inp, name):
    try:
        return int(inp[name])
    except (KeyError, TypeError, ValueError):
        return None


def _sheet_grid(inp):
    """Đọc cols/rows/frames, kiểm tra hợp lệ. Thiếu cols/rows thì suy ra từ số frame."""
    cols, rows, frames = _int_field(inp, "cols"), _int_field(inp, "rows"), _int_field(inp, "frames")
    if cols is None or rows is None:
        if frames is None:
            raise ValueError("Chế độ 'sheet' cần 'cols' và 'rows' (hoặc 'frames')")
        if frames not in AUTO_GRID:
            raise ValueError(f"'frames' phải từ 1 đến {MAX_SHEET_CELLS}")
        cols, rows = AUTO_GRID[frames]
    if not (1 <= cols <= MAX_SHEET_SIDE and 1 <= rows <= MAX_SHEET_SIDE) or cols * rows > MAX_SHEET_CELLS:
        raise ValueError(f"Lưới {cols}x{rows} không hợp lệ (mỗi chiều 1-{MAX_SHEET_SIDE}, tối đa {MAX_SHEET_CELLS} ô)")
    frames = cols * rows if frames is None else frames
    if not (1 <= frames <= cols * rows):
        raise ValueError(f"'frames'={frames} phải nằm trong 1..{cols * rows} (số ô của lưới)")
    cell = _grid_cell(cols, rows)
    if not cell:
        raise ValueError(f"Lưới {cols}x{rows} quá dày, mỗi ô sẽ nhỏ hơn 128 px. Giảm số cột/hàng.")
    return cols, rows, frames, cell


def _tile_character(char, cols, rows, frames, cell):
    """Lát cùng một nhân vật vào `frames` ô đầu tiên (trái->phải, trên->dưới); ô thừa để trắng."""
    from PIL import Image
    white = (255, 255, 255)
    tile = _fit(char, cell, cell, white)
    grid = Image.new("RGB", (cols * cell, rows * cell), white)
    for i in range(frames):
        r, c = divmod(i, cols)
        grid.paste(tile, (c * cell, r * cell))
    return grid


# ── Xử lý ảnh mẫu (Pillow) ──────────────────────────────────────────────────────

def _decode_image(b64, what):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    if isinstance(b64, str) and b64.startswith("data:"):
        b64 = b64.split(",", 1)[-1]
    try:
        img = Image.open(io.BytesIO(base64.b64decode(b64)))
        img.load()
    except Exception as e:  # noqa: BLE001 - mọi lỗi giải mã đều báo cùng một cách
        raise ValueError(f"Không đọc được ảnh '{what}': {e}")
    return img


def _flatten(img, bg):
    """Ảnh có nền trong suốt -> đặt lên màu nền bg (SDXL không có kênh alpha)."""
    from PIL import Image
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        base = Image.new("RGBA", rgba.size, bg + (255,))
        base.alpha_composite(rgba)
        return base.convert("RGB")
    return img.convert("RGB")


def _fit(img, w, h, bg):
    """Đặt ảnh vừa khít trong khung w×h (không méo, đệm màu bg). Sprite nhỏ phóng bằng nearest, số nguyên lần."""
    from PIL import Image
    img = _flatten(img, bg)
    iw, ih = img.size
    small = max(iw, ih) <= 256
    k = min(w / iw, h / ih)
    if small and k >= 1:
        k = int(k)  # phóng số nguyên lần để pixel không bị lệch
    nw, nh = max(1, round(iw * k)), max(1, round(ih * k))
    img = img.resize((nw, nh), Image.NEAREST if small else Image.LANCZOS)
    canvas = Image.new("RGB", (w, h), bg)
    canvas.paste(img, ((w - nw) // 2, (h - nh) // 2))
    return canvas


def _stretch(img, w, h, bg):
    """Kéo giãn đúng w×h (không đệm) — dùng cho lưới pose để các ô khớp ô của ảnh nhân vật."""
    from PIL import Image
    return _flatten(img, bg).resize((w, h), Image.LANCZOS)


def _compose_duo(a, b, w, h):
    """Hai nhân vật cạnh nhau (khung ngang/vuông: trái-phải; khung dọc: trên-dưới)."""
    from PIL import Image
    bg = (255, 255, 255)
    canvas = Image.new("RGB", (w, h), bg)
    if w >= h:
        cells = [(0, 0, w // 2, h), (w // 2, 0, w - w // 2, h)]
    else:
        cells = [(0, 0, w, h // 2), (0, h // 2, w, h - h // 2)]
    for img, (x, y, cw, ch) in zip((a, b), cells):
        canvas.paste(_fit(img, cw, ch, bg), (x, y))
    return canvas


def _png_b64(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _pick_controlnet():
    files = _list_models("controlnet")
    want = os.environ.get("CONTROLNET_NAME", "").strip()
    if want:
        m = _match(want, files)
        if not m:
            raise ValueError(f"CONTROLNET_NAME='{want}' không có trong models/controlnet. Có: {files}")
        return m
    for f in files:
        if "openpose" in f.lower():
            return f
    raise ValueError(f"Không tìm thấy ControlNet OpenPose trong models/controlnet. Có: {files}")


def _strength(inp, mode, legacy):
    default = {
        "pose": _env_num("POSE_STRENGTH", 0.75, 0.05, 1.0),
        "detail": _env_num("DETAIL_STRENGTH", 0.45, 0.05, 1.0),
        "duo": _env_num("DUO_STRENGTH", 0.8, 0.05, 1.0),
        "sheet": _env_num("SHEET_STRENGTH", 0.8, 0.05, 1.0),
    }.get(mode, 1.0)
    if legacy:
        default = _env_num("IMG2IMG_DENOISE", 0.65, 0.05, 1.0)
    try:
        v = float(inp["strength"])
    except (KeyError, TypeError, ValueError):
        return default
    return min(1.0, max(0.05, v))


def _truthy(v):
    return v is True or str(v).strip().lower() in ("1", "true", "yes", "on")


# ── Dựng workflow ───────────────────────────────────────────────────────────────

def build_workflow(inp):
    prompt = str(inp.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Thiếu 'prompt'")

    try:
        seed = int(inp["seed"]) if inp.get("seed") not in (None, "") else random.randint(0, 4294967295)
    except (TypeError, ValueError):
        seed = random.randint(0, 4294967295)

    pixel = _is_pixel(inp.get("size") or os.environ.get("DEFAULT_SIZE", "default"))

    # ── chế độ ──
    mode = str(inp.get("mode") or "").strip().lower()
    legacy = False
    if mode not in MODES:
        legacy = bool(inp.get("image"))  # tương thích: có image mà không có mode = img2img
        mode = "detail" if legacy else "generate"

    img_a = img_b = img_pose = None
    if mode in ("pose", "detail", "duo"):
        if not inp.get("image"):
            raise ValueError(f"Chế độ '{mode}' cần ảnh mẫu ('image')")
        img_a = _decode_image(inp["image"], "image")
    if mode == "duo":
        if not inp.get("image2"):
            raise ValueError("Chế độ 'duo' cần ảnh nhân vật thứ hai ('image2')")
        img_b = _decode_image(inp["image2"], "image2")
    if mode in ("pose", "duo") and inp.get("pose_image"):
        img_pose = _decode_image(inp["pose_image"], "pose_image")

    # ── sprite sheet: cả bộ frame trong một ảnh ──
    sheet = None
    if mode == "sheet":
        if not inp.get("image"):
            raise ValueError("Chế độ 'sheet' cần ảnh nhân vật ('image')")
        if not inp.get("pose_sheet"):
            raise ValueError("Chế độ 'sheet' cần lưới pose ('pose_sheet')")
        sheet = _sheet_grid(inp)  # (cols, rows, frames, cell)
        img_a = _decode_image(inp["image"], "image")
        img_pose = _decode_image(inp["pose_sheet"], "pose_sheet")

    if sheet:
        ratio = None
        W, H = sheet[0] * sheet[3], sheet[1] * sheet[3]
    else:
        ratio = _resolve_ratio(inp.get("ratio"), mode, img_a.size if img_a else None)
        W, H = _canvas_dims(ratio, pixel)

    wf = {"4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _pick_checkpoint()}}}

    # Chuỗi LoRA: checkpoint -> LoRA 1 -> LoRA 2 -> ... (id node bắt đầu từ 20)
    model_ref, clip_ref = ["4", 0], ["4", 1]
    for i, (lora, strength) in enumerate(_lora_stack()):
        nid = str(20 + i)
        wf[nid] = {"class_type": "LoraLoader", "inputs": {
            "model": model_ref, "clip": clip_ref, "lora_name": lora,
            "strength_model": strength, "strength_clip": strength}}
        model_ref, clip_ref = [nid, 0], [nid, 1]

    user_neg = str(inp.get("negative_prompt") or "")
    if sheet:
        prompt = _join(os.environ.get("SHEET_PREFIX", "character sprite sheet, the same character in every frame, "
                                      "evenly spaced grid, plain white background"), prompt)
        user_neg = _join(os.environ.get("SHEET_NEGATIVE", "cropped, overlapping characters, merged characters, text, watermark"), user_neg)
    pos = _join(os.environ.get("PROMPT_PREFIX"), prompt)
    neg = _join(os.environ.get("NEGATIVE_PREFIX"), user_neg)
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": clip_ref}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": clip_ref}}

    # ── ảnh mẫu: khớp đúng W×H của ảnh sinh ra ──
    images = []
    has_ref = mode != "generate"
    if has_ref:
        if sheet:
            ref = _tile_character(img_a, sheet[0], sheet[1], sheet[2], sheet[3])
        elif mode == "duo":
            ref = _compose_duo(img_a, img_b, W, H)
        else:
            ref = _fit(img_a, W, H, (255, 255, 255))
        images.append({"name": REF_NAME, "image": _png_b64(ref)})
        wf["10"] = {"class_type": "LoadImage", "inputs": {"image": REF_NAME}}
        wf["11"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["10", 0], "vae": ["4", 2]}}
        latent = ["11", 0]
    else:
        wf["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}}
        latent = ["5", 0]

    # ── ControlNet OpenPose (đổi tư thế) ──
    positive, negative = ["6", 0], ["7", 0]
    if img_pose is not None:
        skeleton = _truthy(inp.get("pose_is_skeleton"))
        # khung xương: nền đen; ảnh thường: nền trắng rồi để bộ tiền xử lý nhận diện người
        bg = (0, 0, 0) if skeleton else (255, 255, 255)
        # sheet: kéo giãn đúng W×H để các ô khớp ô của ảnh nhân vật; chế độ khác: vừa khít, đệm màu nền
        pose_img = _stretch(img_pose, W, H, bg) if sheet else _fit(img_pose, W, H, bg)
        images.append({"name": POSE_NAME, "image": _png_b64(pose_img)})
        wf["30"] = {"class_type": "LoadImage", "inputs": {"image": POSE_NAME}}
        pose_map = ["30", 0]
        if not skeleton:
            wf["31"] = {"class_type": "OpenposePreprocessor", "inputs": {
                "image": ["30", 0], "detect_hand": "enable", "detect_body": "enable",
                "detect_face": "enable", "resolution": min(1024, max(W, H)),
                "scale_stick_for_xinsr_cn": "disable"}}
            pose_map = ["31", 0]
        wf["32"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": _pick_controlnet()}}
        wf["33"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {
            "positive": positive, "negative": negative, "control_net": ["32", 0], "image": pose_map,
            "strength": _env_num("CONTROL_STRENGTH", 0.9, 0.0, 2.0), "start_percent": 0.0, "end_percent": 1.0}}
        positive, negative = ["33", 0], ["33", 1]

    wf["3"] = {"class_type": "KSampler", "inputs": {
        "seed": seed,
        "steps": _env_num("STEPS", 25, 1, 150, int),
        "cfg": _env_num("CFG", 7.0, 1.0, 30.0),
        "sampler_name": os.environ.get("SAMPLER", "euler"),
        "scheduler": os.environ.get("SCHEDULER", "normal"),
        "denoise": _strength(inp, mode, legacy) if has_ref else 1,
        "model": model_ref, "positive": positive, "negative": negative,
        "latent_image": latent}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}

    save_from = ["8", 0]
    if pixel:  # hạ về pixel ngay trong workflow -> ảnh trả về rất nhỏ
        method = os.environ.get("PIXEL_SCALE_METHOD", "nearest-exact")
        px = int(_env_num("PIXEL_SIZE", 64, 16, 256, int))
        if sheet:  # mỗi ô thành px×px; cả sheet cùng tỷ lệ nên không cần cắt
            pw, ph, crop = sheet[0] * px, sheet[1] * px, "disabled"
        else:
            (pw, ph), crop = _pixel_dims(ratio, px), "center"  # center: không méo khi tỷ lệ lệch nhẹ
        wf["12"] = {"class_type": "ImageScale", "inputs": {
            "image": ["8", 0], "upscale_method": method if method in SCALE_METHODS else "nearest-exact",
            "width": pw, "height": ph, "crop": crop}}
        save_from = ["12", 0]
    wf["9"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "rof_px" if pixel else "rof", "images": save_from}}
    meta = None
    if sheet:
        meta = {"cols": sheet[0], "rows": sheet[1], "frames": sheet[2],
                "cell": int(_env_num("PIXEL_SIZE", 64, 16, 256, int)) if pixel else sheet[3]}
    return wf, (images or None), seed, meta


def handler(job):
    inp = job.get("input") or {}
    if isinstance(inp, dict) and "workflow" not in inp and inp.get("prompt") is not None:
        try:
            wf, images, seed, meta = build_workflow(inp)
        except ValueError as e:
            return {"error": str(e)}
        except Exception as e:  # noqa: BLE001 - lỗi bất ngờ khi xử lý ảnh vẫn trả về dạng lỗi của worker
            return {"error": f"Lỗi khi dựng workflow ({type(e).__name__}): {e}"}
        new_input = {"workflow": wf}
        if images:
            new_input["images"] = images
        res = _load_orig().handler({**job, "input": new_input})
        if isinstance(res, dict) and "error" not in res:
            res.setdefault("seed", seed)
            if meta:
                res.setdefault("sheet", meta)
        return res
    return _load_orig().handler(job)  # có sẵn workflow (hoặc input lạ): để worker gốc xử lý


if __name__ == "__main__":
    import runpod
    print("rof-handler - Starting handler (prompt mode + workflow passthrough)...")
    runpod.serverless.start({"handler": handler})
