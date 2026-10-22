# rof-pixel-docker

Dockerfiles + GitHub Actions CI để build và push ComfyUI worker images lên **GitHub Container Registry (ghcr.io)** cho RunPod Serverless.

## Images

| Endpoint | Image | Mô tả |
|---|---|---|
| Image | `ghcr.io/rageoffire/rof-pixel-image` | SDXL Pixel Art |
| Video | `ghcr.io/rageoffire/rof-pixel-video` | Wan 2.2 TI2V-5B |

## Cấu trúc repo

```
├── image/Dockerfile       ← Image endpoint (SDXL pixel art)
├── video/Dockerfile       ← Video endpoint (Wan 2.2)
└── .github/workflows/
    └── docker-publish.yml ← Build & push lên ghcr.io
```

## Cách dùng

### Chạy thủ công (Actions → Run workflow)

| Input | Ví dụ | Mô tả |
|---|---|---|
| `target` | `both` / `image` / `video` | Build image nào |
| `base_tag` | `5.1.0-base` | Tag của [worker-comfyui](https://github.com/runpod-workers/worker-comfyui/releases) |
| `image_tag` | `latest` / `v1` | Tag gán cho image output |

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
2. Container Image: `ghcr.io/rageoffire/rof-pixel-image:latest`
3. Nếu package private → thêm credentials tại RunPod Settings:
   - Registry: `ghcr.io`
   - Username: `RageOfFire`
   - Password: GitHub PAT với scope `read:packages`

## Tham khảo

- [worker-comfyui releases](https://github.com/runpod-workers/worker-comfyui/releases)
- [Customization guide](https://github.com/runpod-workers/worker-comfyui/blob/main/docs/customization.md)
- [Wan 2.2 workflows](https://comfyanonymous.github.io/ComfyUI_examples/wan22/)
