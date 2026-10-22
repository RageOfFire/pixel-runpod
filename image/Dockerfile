# ── RunPod worker-comfyui — Image Endpoint (SDXL Pixel Art) ──────────────────
# Base: https://github.com/runpod-workers/worker-comfyui/releases
ARG BASE_TAG=5.1.0-base
FROM runpod/worker-comfyui:${BASE_TAG}

# ── Custom nodes ──────────────────────────────────────────────────────────────
# Add / remove as needed. Verify each identifier at:
# https://github.com/ltdrdata/ComfyUI-Manager
# RUN comfy node install comfyui-manager
# RUN comfy node install efficiency-nodes-comfyui

# ── Model downloads ───────────────────────────────────────────────────────────
# Uncomment and replace with a real, publicly accessible URL.
# Check the model license before use.
#
# RUN comfy model download \
#       --url https://example.org/pixel-art-xl.safetensors \
#       --relative-path models/checkpoints \
#       --filename pixel-art-xl.safetensors
#
# For large models, prefer a RunPod Network Volume instead of baking
# weights into the image (keeps image size small and rebuilds fast).

# ── Labels ────────────────────────────────────────────────────────────────────
LABEL org.opencontainers.image.source="https://github.com/RageOfFire/rof-pixel-docker"
LABEL org.opencontainers.image.description="ComfyUI worker — Image endpoint (SDXL Pixel Art)"
LABEL profile="image"
