# rof-pixel-docker

Dockerfiles + GitHub Actions CI để build và push ComfyUI worker images lên **GitHub Container Registry (ghcr.io)** cho RunPod Serverless.

## Images

Tag mới nhất: **`latest`**

| Endpoint | Image                                | Tag      | Mô tả           |
| -------- | ------------------------------------ | -------- | --------------- |
| Image    | `ghcr.io/rageoffire/rof-pixel-image` | `latest` | SDXL Pixel Art  |
| Video    | `ghcr.io/rageoffire/rof-pixel-video` | `latest` | Wan 2.2 TI2V-5B |

Pull về máy:

```bash
docker pull ghcr.io/rageoffire/rof-pixel-image:latest
docker pull ghcr.io/rageoffire/rof-pixel-video:latest
```

Xem danh sách package/tag tại: https://github.com/RageOfFire?tab=packages

## Tài nguyên tối thiểu để chạy

> Cần GPU NVIDIA (driver hỗ trợ CUDA 12.x). Chạy bằng CPU không được hỗ trợ.

| Endpoint | VRAM tối thiểu | VRAM khuyến nghị | RAM   | Container disk (không dùng Volume) | Network Volume (khuyến nghị) | GPU RunPod gợi ý          |
| -------- | -------------- | ---------------- | ----- | ---------------------------------- | ---------------------------- | ------------------------- |
| Image    | 8 GB           | 12 GB+           | 16 GB | 30 GB                              | 10 GB+                       | RTX A4000 / L4 / RTX 3090 |
| Video    | 8 GB (offload) | 24 GB            | 32 GB | 50 GB                              | 25 GB+                       | L4 / RTX A5000 / RTX 4090 |

Ghi chú:

- Image **không nhúng sẵn model** (giữ image nhỏ, tiết kiệm dung lượng GHCR/CI). Model được tải khi container khởi động, xem mục [Model](#model-tải-khi-khởi-động).
- Nếu **không gắn Network Volume**, model được tải lại ở mỗi lần cold start và nằm trên Container disk (nên dùng số ở cột Container disk). Gắn Network Volume thì chỉ tải một lần.
- Wan 2.2 5B chạy được trên 8 GB VRAM nhờ cơ chế offload của ComfyUI nhưng sẽ chậm; độ phân giải và số frame càng cao thì càng cần nhiều VRAM.
- Trên RunPod Serverless, nên bật FlashBoot và đặt Active Workers = 0 nếu muốn tiết kiệm chi phí (đổi lại cold start lâu hơn).

## Model (tải khi khởi động)

Script `download_models.sh` chạy trước ComfyUI, đọc biến môi trường `MODEL_URLS` và tải các file chưa có. Mặc định (đã set sẵn trong Dockerfile):

- **Image:** SDXL 1.0 base, [Pixel Art XL LoRA](https://huggingface.co/nerijs/pixel-art-xl) (trigger word `pixel art`), SDXL VAE fp16 fix.
- **Video:** `wan2.2_ti2v_5B_fp16`, `umt5_xxl_fp8_e4m3fn_scaled`, `wan2.2_vae` (từ [Comfy-Org/Wan_2.2_ComfyUI_Repackaged](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged)).

### Đổi nguồn tải / thêm model

Đặt biến môi trường `MODEL_URLS` trong cấu hình RunPod Endpoint (ghi đè mặc định). Mỗi model là một mục `thư_mục|tên_file|url`, các mục cách nhau bằng `;` hoặc xuống dòng:

```
checkpoints|my_model.safetensors|https://my-bucket.r2.dev/my_model.safetensors;loras||https://example.com/x.safetensors
```

- `thư_mục` nằm trong `models/` của ComfyUI: `checkpoints`, `loras`, `vae`, `diffusion_models`, `text_encoders`, ...
- `tên_file` có thể để trống (lấy từ URL).
- Nguồn nào cũng được miễn là link tải trực tiếp: Hugging Face, S3/R2/MinIO, Civitai...

| Biến            | Ý nghĩa                                                         |
| --------------- | --------------------------------------------------------------- |
| `MODEL_URLS`    | Danh sách model cần tải (xem trên)                              |
| `HF_TOKEN`      | Token Hugging Face cho model private/gated                      |
| `CIVITAI_TOKEN` | Token Civitai                                                   |
| `MODEL_STRICT`  | `true` (mặc định): tải lỗi thì dừng worker; `false`: bỏ qua lỗi |

Nếu có **Network Volume** gắn tại `/runpod-volume`, model được lưu trên Volume (tải một lần, các worker dùng chung) và tự động liên kết vào ComfyUI.

## Cấu trúc repo

```
├── image/Dockerfile       ← Image endpoint (SDXL pixel art)
├── image/download_models.sh
├── video/Dockerfile       ← Video endpoint (Wan 2.2)
├── video/download_models.sh   ← (giống file của image)
└── .github/workflows/
    └── docker-publish.yml ← Build & push lên ghcr.io
```

## Cách dùng

### Chạy thủ công (Actions → Run workflow)

| Input       | Ví dụ                      | Mô tả                                                                               |
| ----------- | -------------------------- | ----------------------------------------------------------------------------------- |
| `target`    | `both` / `image` / `video` | Build image nào                                                                     |
| `base_tag`  | `5.1.0-base`               | Tag của [worker-comfyui](https://github.com/runpod-workers/worker-comfyui/releases) |
| `image_tag` | `latest` / `v1`            | Tag gán cho image output                                                            |

### Tự động trigger

Workflow cũng tự chạy khi push lên `main` nếu có thay đổi trong `image/Dockerfile` hoặc `video/Dockerfile`.

## Thêm custom nodes

Mở `image/Dockerfile` hoặc `video/Dockerfile`, bỏ comment hoặc thêm dòng cần thiết:

```dockerfile
RUN comfy node install comfyui-manager
```

Commit và push → workflow tự chạy. (Model thì cấu hình qua `MODEL_URLS`, không cần sửa Dockerfile.)

## Dùng trên RunPod

1. Vào [RunPod Console](https://www.runpod.io/console/serverless) → New Endpoint
2. Container Image:
   - Image: `ghcr.io/rageoffire/rof-pixel-image:latest`
   - Video: `ghcr.io/rageoffire/rof-pixel-video:latest`
3. Chọn GPU đáp ứng [tài nguyên tối thiểu](#tài-nguyên-tối-thiểu-để-chạy) ở trên.
4. Nếu package private → thêm credentials tại RunPod Settings:
   - Registry: `ghcr.io`
   - Username: `RageOfFire`
   - Password: GitHub PAT với scope `read:packages`

## Tham khảo

- [worker-comfyui releases](https://github.com/runpod-workers/worker-comfyui/releases)
- [Customization guide](https://github.com/runpod-workers/worker-comfyui/blob/main/docs/customization.md)
- [Wan 2.2 workflows](https://comfyanonymous.github.io/ComfyUI_examples/wan22/)
