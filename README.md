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

| Endpoint | VRAM tối thiểu | VRAM khuyến nghị | RAM   | Container disk | Network Volume (model) | GPU RunPod gợi ý          |
| -------- | -------------- | ---------------- | ----- | -------------- | ---------------------- | ------------------------- |
| Image    | 8 GB           | 12 GB+           | 16 GB | 20 GB          | 10 GB+                 | RTX A4000 / L4 / RTX 3090 |
| Video    | 16 GB          | 24 GB            | 32 GB | 20 GB          | 30 GB+                 | L4 / RTX A5000 / RTX 4090 |

Ghi chú:

- Image build ra **không nhúng sẵn model** (các dòng tải model trong Dockerfile đang được comment). Nên gắn **RunPod Network Volume** chứa model: SDXL pixel art checkpoint cho Image, bộ model Wan 2.2 TI2V-5B (20 GB+) cho Video.
- Nếu bạn nhúng model trực tiếp vào image, hãy tăng Container disk tương ứng với dung lượng model.
- Video (Wan 2.2) tốn VRAM hơn nhiều so với Image; độ phân giải và số frame càng cao thì càng cần nhiều VRAM.
- Trên RunPod Serverless, nên bật FlashBoot và đặt Active Workers = 0 nếu muốn tiết kiệm chi phí (đổi lại cold start lâu hơn).

## Cấu trúc repo

```
├── image/Dockerfile       ← Image endpoint (SDXL pixel art)
├── video/Dockerfile       ← Video endpoint (Wan 2.2)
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

## Thêm custom nodes / model downloads

Mở `image/Dockerfile` hoặc `video/Dockerfile`, bỏ comment các dòng cần thiết:

```dockerfile
# Custom nodes
RUN comfy node install comfyui-manager

# Model download
RUN comfy model download \
      --url https://example.org/model.safetensors \
      --relative-path models/checkpoints \
      --filename model.safetensors
```

Commit và push → workflow tự chạy.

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
