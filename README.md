# rof-pixel-docker

Pipeline tạo **sprite / animation pixel art bằng AI**: ComfyUI chạy trên **RunPod** (GPU thuê theo nhu cầu), model tải từ **Civitai**, điều khiển pose bằng **ControlNet OpenPose XL**, hạ về pixel thật bằng **PixelArt-Detector**, chỉnh sửa cuối cùng trong **Aseprite**.

Repo này build 2 Docker image lên **GitHub Container Registry (ghcr.io)** bằng GitHub Actions:

| Image | Dùng cho | Chạy ở đâu | Model lấy từ đâu |
| --- | --- | --- | --- |
| `ghcr.io/rageoffire/rof-pixel-serverless` | Gọi qua API, trả tiền theo giây khi có job | RunPod **Serverless** | Tải từ Civitai **lúc build**, nằm sẵn trong image |
| `ghcr.io/rageoffire/rof-pixel-pod` | Mở giao diện ComfyUI, thử workflow, nối với Aseprite | RunPod **Pod** | Tải từ Civitai **lần đầu chạy**, lưu trên Network Volume |

Quy trình gợi ý: dùng **Pod** để dựng và thử workflow → xuất workflow dạng **API JSON** → chạy hàng loạt trên **Serverless**.

```
├── serverless/
│   ├── Dockerfile         ← worker-comfyui + nodes + ControlNet + model Civitai (build-time)
│   └── civitai_get.sh     ← tải model Civitai bằng token (qua BuildKit secret)
├── pod/
│   ├── Dockerfile         ← ComfyUI + nodes cho Pod
│   ├── rof-start.sh       ← lần đầu chạy: tải model về /workspace, rồi khởi động ComfyUI
│   └── extra_model_paths.yaml
├── tools/run_workflow.py  ← gọi endpoint Serverless từ máy bạn, lưu ảnh ra file
└── .github/workflows/docker-publish.yml
```

---

## 1. Tài nguyên & tài khoản cần có

| Thứ cần | Dùng để | Lấy ở đâu |
| --- | --- | --- |
| Tài khoản **GitHub** | Chạy Actions, lưu image trên ghcr.io | github.com |
| Tài khoản **RunPod** + nạp credit | Thuê GPU | runpod.io |
| **RunPod API key** | Gọi endpoint Serverless | RunPod → Settings → API Keys |
| Tài khoản **Civitai** + **API key** | Tải checkpoint/LoRA (nhiều model yêu cầu đăng nhập) | Civitai → Account Settings → API Keys |
| **Model Version ID** của checkpoint và LoRA | Biết tải model nào | Trang model Civitai → chuột phải nút **Download** → Copy link; số cuối của `https://civitai.com/api/download/models/<ID>` là Version ID |
| **Aseprite** (tuỳ chọn) | Chỉnh sprite, ghép animation | aseprite.org |
| Python 3.8+ (tuỳ chọn) | Chạy `tools/run_workflow.py` | python.org |

**Model gợi ý** (tự kiểm tra giấy phép và Version ID trên Civitai trước khi dùng):

- Checkpoint SDXL: Illustrious-XL hoặc Pony Diffusion V6 XL.
- LoRA pixel art: Pixel Art XL (nerijs), thêm 1 LoRA pixel art/sprite khác nếu cần.
- ControlNet OpenPose XL: **đã tải sẵn** trong image (từ HuggingFace `thibaud/controlnet-openpose-sdxl-1.0`).

**Cấu hình máy RunPod** (SDXL + ControlNet):

| | Tối thiểu | Khuyến nghị |
| --- | --- | --- |
| GPU NVIDIA (CUDA 12.x) | 16 GB VRAM | 24 GB (RTX 3090 / 4090 / L4 / A5000) |
| Container disk | 20 GB | 30 GB (Serverless: image đã chứa model nên cần lớn hơn) |
| Network Volume (chỉ Pod) | 30 GB | 50 GB mounted tại `/workspace` |

Chi phí đổi theo thời điểm, xem trang giá RunPod. Pod tính tiền theo giờ khi còn bật, Serverless tính theo giây khi có job. Nhớ **tắt Pod** khi không dùng; model trên Network Volume vẫn được giữ.

---

## 2. Thiết lập repo (làm một lần)

1. GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**
   - Tên: `CIVITAI_TOKEN`, giá trị: API key Civitai.
2. Settings → **Actions → General → Workflow permissions**: chọn *Read and write permissions* (để đẩy image lên ghcr.io).
3. (Nếu muốn RunPod kéo image private) tạo PAT chỉ có scope `read:packages`, rồi thêm vào RunPod → Settings → Container Registry Auth: registry `ghcr.io`, username `RageOfFire`, password là PAT đó. Hoặc đặt package ở chế độ Public.

---

## 3A. Serverless (gọi bằng API)

### Build image có model
**Actions → Build & Push to GHCR → Run workflow**

| Input | Ví dụ | Ý nghĩa |
| --- | --- | --- |
| `target` | `serverless` | |
| `checkpoint_ids` | `123456` | Version ID checkpoint (nhiều ID: cách nhau bằng dấu cách) |
| `lora_ids` | `135931 234567` | Version ID các LoRA |
| `base_tag` | `5.1.0-base` | Tag [worker-comfyui](https://github.com/runpod-workers/worker-comfyui/releases) |
| `image_tag` | `v1` | Tag của image đầu ra |

Xem log bước build để biết **tên file model thật** (dòng `ls -la`); bạn sẽ cần tên này trong workflow.

> Khi push lên `main`, workflow tự build bản **không có model** với tag `base` để kiểm tra Dockerfile; tag này không đè lên tag có model.

### Tạo endpoint
1. RunPod → Serverless → **New Endpoint** → Container Image: `ghcr.io/rageoffire/rof-pixel-serverless:v1`
2. Chọn GPU ≥ 16 GB VRAM (khuyến nghị 24 GB). Active Workers = 0, bật FlashBoot nếu muốn tiết kiệm.
3. Ghi lại **Endpoint ID**.

### Gọi API
Trong ComfyUI (bản Pod hoặc local): bật *Dev mode options* → **Save (API Format)** để lấy `workflow_api.json`, rồi:

```bash
export RUNPOD_API_KEY=...
export RUNPOD_ENDPOINT_ID=...
python tools/run_workflow.py workflow_api.json -o out/
```

Hoặc gọi trực tiếp: `POST https://api.runpod.ai/v2/<ENDPOINT_ID>/runsync` với header `Authorization: Bearer <API_KEY>` và body `{"input": {"workflow": { ...workflow_api.json... }}}`.

---

## 3B. Pod (giao diện ComfyUI + Aseprite)

1. RunPod → Pods → Deploy, GPU 24 GB.
2. Container Image: `ghcr.io/rageoffire/rof-pixel-pod:latest`
3. Container Disk 20 GB, **Network Volume 50 GB mount tại `/workspace`**.
4. Expose HTTP port **8188**.
5. Environment Variables (nên dùng RunPod Secrets cho token):

| Biến | Ví dụ |
| --- | --- |
| `CIVITAI_TOKEN` | API key Civitai |
| `CHECKPOINT_VERSION_ID` | Version ID checkpoint |
| `LORA_VERSION_IDS` | `135931 234567` |
| `CONTROLNET_URL` | (tuỳ chọn) mặc định OpenPoseXL2 |

Lần đầu chạy, Pod tự tải model vào `/workspace/models` (các lần sau bỏ qua). Ảnh sinh ra nằm ở `/workspace/output`. Truy cập: `https://<POD-ID>-8188.proxy.runpod.net`.

### Nối với Aseprite
1. Tải một extension/script cầu nối Aseprite ↔ ComfyUI (tìm trên GitHub, ví dụ "Aseprite ComfyUI"), đặt file `.lua` vào `File → Scripts → Open Scripts Folder`.
2. Đổi địa chỉ server mặc định `http://127.0.0.1:8188` thành URL proxy của Pod.

> Các script Aseprite thường nói chuyện với server ComfyUI chạy liên tục, nên dùng được với **Pod**. Với **Serverless** cần dùng `tools/run_workflow.py` hoặc viết thêm lớp trung gian.

---

## 4. Quy trình animation pixel art

1. **Canvas & pose:** tạo sprite 64×64 hoặc 128×128 trong Aseprite; mỗi frame (1–8) vẽ một hình que/mannequin làm pose tham chiếu.
2. **Workflow ComfyUI:** checkpoint + LoRA pixel art (strength 0.8–1.0) → ControlNet OpenPose (ảnh pose từ Aseprite). **Khóa seed** (`fixed`), giữ nguyên prompt và LoRA, chỉ đổi ảnh pose để nhân vật nhất quán giữa các frame.
3. **Hạ pixel:** đưa kết quả qua node **PixelArt-Detector** (hoặc `Sprite → Sprite Size` với Nearest-Neighbor trong Aseprite).
4. **Palette:** áp một bảng màu `.gpl` cố định cho mọi frame (`Sprite → Color Mode → Indexed`) để không bị nhấp nháy màu.

---

## 5. Xử lý sự cố

| Triệu chứng | Nguyên nhân thường gặp |
| --- | --- |
| Build lỗi 401/403 khi tải Civitai | Thiếu/sai secret `CIVITAI_TOKEN`, hoặc Version ID sai |
| Build hết dung lượng | Quá nhiều model trong một image; giảm bớt hoặc chuyển sang Pod + Network Volume |
| `ghcr.io` từ chối pull trên RunPod | Package private mà chưa thêm Container Registry Auth |
| ComfyUI báo không thấy model | Tên file trong workflow khác tên file thật (xem log build / `ls /comfyui/models/...`) |
| Pod không có model | Chưa đặt `CHECKPOINT_VERSION_ID`/`CIVITAI_TOKEN`; xem log Pod |

## 6. Bảo mật

- **Không dán token vào chat, commit hay Dockerfile.** Dùng GitHub Secrets / RunPod Secrets.
- Token Civitai chỉ tồn tại trong bước build (BuildKit secret) và không nằm trong image.
- File `.env*` đã nằm trong `.gitignore`.

## Tham khảo

- [worker-comfyui](https://github.com/runpod-workers/worker-comfyui) · [releases](https://github.com/runpod-workers/worker-comfyui/releases)
- [ComfyUI-PixelArt-Detector](https://github.com/dimtoneff/ComfyUI-PixelArt-Detector) · [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux)
- [ControlNet OpenPose SDXL](https://huggingface.co/thibaud/controlnet-openpose-sdxl-1.0)
