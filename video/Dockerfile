# ── RunPod worker-comfyui — Video Endpoint (Wan 2.2 TI2V-5B) ─────────────────
# Base: https://github.com/runpod-workers/worker-comfyui/releases
ARG BASE_TAG=5.1.0-base
FROM runpod/worker-comfyui:${BASE_TAG}

# ── Custom nodes ──────────────────────────────────────────────────────────────
# Wan 2.2 typically needs specific node packs. Add them here.
# RUN comfy node install comfyui-manager
# RUN comfy node install comfyui-videohelpersuite

# ── Models: downloaded at container start, NOT baked into the image ──────────
# Official workflow: https://comfyanonymous.github.io/ComfyUI_examples/wan22/
# Format: "subdir|filename|url" entries separated by ";"
# Override MODEL_URLS in the RunPod endpoint env vars to use another source
# (Hugging Face, S3/R2, Civitai, ...). Set HF_TOKEN / CIVITAI_TOKEN if needed.
# Attach a Network Volume to download only once (~18 GB total):
#   - wan2.2_ti2v_5B_fp16 (~10 GB), umt5_xxl_fp8_e4m3fn_scaled (~6.7 GB), wan2.2_vae
ENV MODEL_URLS="diffusion_models|wan2.2_ti2v_5B_fp16.safetensors|https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors;\
text_encoders|umt5_xxl_fp8_e4m3fn_scaled.safetensors|https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors;\
vae|wan2.2_vae.safetensors|https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors"

COPY download_models.sh /download_models.sh
RUN chmod +x /download_models.sh

# Download models (skips files that already exist), then start the worker
CMD ["/bin/bash", "-c", "/download_models.sh && exec /start.sh"]

# ── Labels ────────────────────────────────────────────────────────────────────
LABEL org.opencontainers.image.source="https://github.com/RageOfFire/rof-pixel-docker"
LABEL org.opencontainers.image.description="ComfyUI worker — Video endpoint (Wan 2.2 TI2V-5B)"
LABEL profile="video"
