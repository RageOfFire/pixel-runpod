# rof-pixel-docker

Docker image cho **RunPod Serverless** tạo **sprite / animation pixel art bằng AI**: ComfyUI chạy trên GPU thuê theo giây, model tải từ **Civitai** ngay lúc build, điều khiển pose bằng **ControlNet OpenPose XL**, hạ về pixel thật bằng **PixelArt-Detector**, chỉnh cuối trong **Aseprite**.

Image được build bằng GitHub Actions và đẩy lên **GitHub Container Registry**: `ghcr.io/rageoffire/rof-pixel-serverless`

```
├── serverless/
│   ├── Dockerfile         ← worker-comfyui + nodes + ControlNet + model Civitai (build-time)
│   └── civitai_get.sh     ← tải model Civitai bằng token (qua BuildKit secret)
├── tools/run_workflow.py  ← gọi endpoint từ máy bạn, lưu ảnh ra file
└── .github/workflows/docker-publish.yml
```

---

## 1. Tài nguyên & tài khoản cần có

| Thứ cần | Dùng để | Lấy ở đâu |
| --- | --- | --- |
| Tài khoản **GitHub** | Chạy Actions, lưu image trên ghcr.io | github.com |
| Tài khoản **RunPod** + nạp credit | Thuê GPU Serverless | runpod.io |
| **RunPod API key** | Gọi endpoint | RunPod → Settings → API Keys |
| Tài khoản **Civitai** + **API key** | Tải checkpoint/LoRA (nhiều model yêu cầu đăng nhập) | Civitai → Account Settings → API Keys |
| **Model Version ID** của checkpoint và LoRA | Biết tải model nào | Trang model Civitai → chuột phải nút **Download** → Copy link; số cuối của `https://civitai.com/api/download/models/<ID>` là Version ID |
| **ComfyUI** (chạy local, để dựng workflow) | Xuất `workflow_api.json` | github.com/comfyanonymous/ComfyUI |
| **Aseprite** (tuỳ chọn) | Chỉnh sprite, ghép animation | aseprite.org |
| Python 3.8+ | Chạy `tools/run_workflow.py` | python.org |

**Model gợi ý** (tự kiểm tra giấy phép và Version ID trên Civitai trước khi dùng):

- Checkpoint SDXL: Illustrious-XL hoặc Pony Diffusion V6 XL.
- LoRA pixel art: Pixel Art XL (nerijs), thêm 1 LoRA pixel art/sprite khác nếu cần.
- ControlNet OpenPose XL: **đã tải sẵn** trong image (HuggingFace `thibaud/controlnet-openpose-sdxl-1.0`).

**Cấu hình endpoint RunPod** (SDXL + ControlNet):

| | Tối thiểu | Khuyến nghị |
| --- | --- | --- |
| GPU NVIDIA (CUDA 12.x) | 16 GB VRAM | 24 GB (RTX 3090 / 4090 / L4 / A5000) |
| Container disk | 30 GB | 40 GB (image đã chứa model, tăng theo số model) |

Chi phí đổi theo thời điểm, xem trang giá RunPod. Serverless chỉ tính tiền khi có job chạy.

---

## 2. Thiết lập repo (làm một lần)

1. GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**
   - Tên: `CIVITAI_TOKEN`, giá trị: API key Civitai.
2. Settings → **Actions → General → Workflow permissions**: chọn *Read and write permissions* (để đẩy image lên ghcr.io).
3. Để RunPod kéo được image: đặt package ở chế độ **Public**, hoặc tạo PAT chỉ có scope `read:packages` rồi thêm vào RunPod → Settings → Container Registry Auth (registry `ghcr.io`, username `RageOfFire`, password là PAT đó).

---

## 3. Build image có model

**Actions → Build & Push Serverless image to GHCR → Run workflow**

| Input | Ví dụ | Ý nghĩa |
| --- | --- | --- |
| `checkpoint_ids` | `123456` | Version ID checkpoint (nhiều ID: cách nhau bằng dấu cách) |
| `lora_ids` | `135931 234567` | Version ID các LoRA |
| `base_tag` | `5.1.0-base` | Tag [worker-comfyui](https://github.com/runpod-workers/worker-comfyui/releases) |
| `image_tag` | `v1` | Tag của image đầu ra |

Xem log bước build để biết **tên file model thật** (dòng `ls -la`); bạn cần tên này trong workflow.

> Khi push lên `main`, workflow tự build bản **không có model** với tag `base` để kiểm tra Dockerfile; tag này không đè lên tag có model.

## 4. Tạo endpoint

1. RunPod → Serverless → **New Endpoint** → Container Image: `ghcr.io/rageoffire/rof-pixel-serverless:v1`
2. Chọn GPU ≥ 16 GB VRAM (khuyến nghị 24 GB). Active Workers = 0; bật FlashBoot nếu muốn cold start nhanh hơn.
3. Ghi lại **Endpoint ID**.

## 5. Gọi API

Dựng workflow trong ComfyUI chạy local: bật *Dev mode options* → **Save (API Format)** để lấy `workflow_api.json`. Tên checkpoint/LoRA trong workflow phải khớp tên file đã tải trong image. Sau đó:

```bash
export RUNPOD_API_KEY=...
export RUNPOD_ENDPOINT_ID=...
python tools/run_workflow.py workflow_api.json -o out/
```

Hoặc gọi trực tiếp: `POST https://api.runpod.ai/v2/<ENDPOINT_ID>/runsync` với header `Authorization: Bearer <API_KEY>` và body `{"input": {"workflow": { ...workflow_api.json... }}}`.

> Aseprite không gọi trực tiếp được endpoint Serverless (cần API key và định dạng `/run`). Quy trình thực tế: vẽ pose trong Aseprite → xuất PNG → chạy `run_workflow.py` → nhập ảnh kết quả lại Aseprite.

---

## 6. Quy trình animation pixel art

1. **Canvas & pose:** tạo sprite 64×64 hoặc 128×128 trong Aseprite; mỗi frame (1–8) vẽ một hình que/mannequin làm pose tham chiếu.
2. **Workflow ComfyUI:** checkpoint + LoRA pixel art (strength 0.8–1.0) → ControlNet OpenPose (ảnh pose từ Aseprite). **Khóa seed** (`fixed`), giữ nguyên prompt và LoRA, chỉ đổi ảnh pose để nhân vật nhất quán giữa các frame.
3. **Hạ pixel:** đưa kết quả qua node **PixelArt-Detector** (hoặc `Sprite → Sprite Size` với Nearest-Neighbor trong Aseprite).
4. **Palette:** áp một bảng màu `.gpl` cố định cho mọi frame (`Sprite → Color Mode → Indexed`) để không bị nhấp nháy màu.

---

## 7. Xử lý sự cố

| Triệu chứng | Nguyên nhân thường gặp |
| --- | --- |
| Build lỗi 401/403 khi tải Civitai | Thiếu/sai secret `CIVITAI_TOKEN`, hoặc Version ID sai |
| Build hết dung lượng | Quá nhiều model trong một image; giảm bớt model |
| RunPod không pull được image | Package `ghcr.io` đang private mà chưa thêm Container Registry Auth |
| ComfyUI báo không thấy model | Tên file trong workflow khác tên file thật (xem log build) |
| Job chạy lâu ở lần đầu | Cold start: worker phải kéo image lớn; dùng FlashBoot hoặc Active Workers ≥ 1 |

## 8. Bảo mật

- **Không dán token vào chat, commit hay Dockerfile.** Dùng GitHub Secrets / RunPod Secrets.
- Token Civitai chỉ tồn tại trong bước build (BuildKit secret) và không nằm trong image.
- File `.env*` đã nằm trong `.gitignore`.

## Tham khảo

- [worker-comfyui](https://github.com/runpod-workers/worker-comfyui) · [releases](https://github.com/runpod-workers/worker-comfyui/releases)
- [ComfyUI-PixelArt-Detector](https://github.com/dimtoneff/ComfyUI-PixelArt-Detector) · [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux)
- [ControlNet OpenPose SDXL](https://huggingface.co/thibaud/controlnet-openpose-sdxl-1.0)
