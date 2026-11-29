# ── RunPod worker-comfyui — Image Endpoint (SDXL Pixel Art) ──────────────────
# Base: https://github.com/runpod-workers/worker-comfyui/releases
ARG BASE_TAG=5.1.0-base
FROM runpod/worker-comfyui:${BASE_TAG}

# ── Custom nodes ──────────────────────────────────────────────────────────────
# Add / remove as needed. Verify each identifier at:
# https://github.com/ltdrdata/ComfyUI-Manager
# RUN comfy node install comfyui-manager
# RUN comfy node install efficiency-nodes-comfyui

# ── Models: downloaded at container start, NOT baked into the image ──────────
# Format: "subdir|filename|url" entries separated by ";"
# Override MODEL_URLS in the RunPod endpoint env vars to use another source
# (Hugging Face, S3/R2, Civitai, ...). Set HF_TOKEN / CIVITAI_TOKEN if needed.
# Attach a Network Volume to download only once.
#   - SDXL 1.0 base (~6.9 GB), Pixel Art XL LoRA (~171 MB, trigger: "pixel art"),
#     SDXL VAE fp16 fix (~335 MB)
# Check each model's license before use.
ENV MODEL_URLS="checkpoints|sd_xl_base_1.0.safetensors|https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors;\
loras|pixel-art-xl.safetensors|https://huggingface.co/nerijs/pixel-art-xl/resolve/main/pixel-art-xl.safetensors;\
vae|sdxl_vae_fp16_fix.safetensors|https://huggingface.co/madebyollin/sdxl-vae-fp16-fix/resolve/main/sdxl.vae.safetensors"

COPY download_models.sh /download_models.sh
RUN chmod +x /download_models.sh

# Download models (skips files that already exist), then start the worker
CMD ["/bin/bash", "-c", "/download_models.sh && exec /start.sh"]

# ── Labels ────────────────────────────────────────────────────────────────────
LABEL org.opencontainers.image.source="https://github.com/RageOfFire/rof-pixel-docker"
LABEL org.opencontainers.image.description="ComfyUI worker — Image endpoint (SDXL Pixel Art)"
LABEL profile="image"
