# ── RunPod worker-comfyui — Video Endpoint (Wan 2.2 TI2V-5B) ─────────────────
# Base: https://github.com/runpod-workers/worker-comfyui/releases
ARG BASE_TAG=5.1.0-base
FROM runpod/worker-comfyui:${BASE_TAG}

# ── Custom nodes ──────────────────────────────────────────────────────────────
# Wan 2.2 typically needs specific node packs. Add them here.
# RUN comfy node install comfyui-manager
# RUN comfy node install comfyui-videohelpersuite

# ── Model downloads ───────────────────────────────────────────────────────────
# Wan 2.2 TI2V-5B requires multiple model components.
# Follow the exact official workflow:
# https://comfyanonymous.github.io/ComfyUI_examples/wan22/
#
# Recommended: use a RunPod Network Volume for Wan 2.2 weights.
# The full model set is large (20 GB+); baking into the image is impractical.
#
# If you have a stable, accessible URL:
# RUN comfy model download \
#       --url https://example.org/wan2.2-ti2v-5b.safetensors \
#       --relative-path models/checkpoints \
#       --filename wan2.2-ti2v-5b.safetensors

# ── Labels ────────────────────────────────────────────────────────────────────
LABEL org.opencontainers.image.source="https://github.com/RageOfFire/rof-pixel-docker"
LABEL org.opencontainers.image.description="ComfyUI worker — Video endpoint (Wan 2.2 TI2V-5B)"
LABEL profile="video"
