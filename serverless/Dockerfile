# syntax=docker/dockerfile:1.7
# ── RunPod Serverless (worker-comfyui) + pixel-art stack + model Civitai tải lúc build ──
# Token Civitai truyền bằng BuildKit secret -> KHÔNG nằm trong layer của image.
ARG BASE_TAG=5.1.0-base
FROM runpod/worker-comfyui:${BASE_TAG}

# Base image không có sẵn curl
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Custom nodes (ComfyUI nằm ở /comfyui trong worker-comfyui)
WORKDIR /comfyui/custom_nodes
RUN git clone --depth 1 https://github.com/dimtoneff/ComfyUI-PixelArt-Detector.git \
    && git clone --depth 1 https://github.com/Fannovel16/comfyui_controlnet_aux.git \
    && for d in */; do \
         if [ -f "$d/requirements.txt" ]; then pip install --no-cache-dir -r "$d/requirements.txt" || true; fi; \
       done

# Tải sẵn trọng số bộ nhận diện OpenPose (~vài trăm MB) để worker không phải tải lại mỗi lần khởi động.
# Best-effort: nếu lỗi thì build vẫn tiếp tục và trọng số sẽ được tải ở lần dùng đầu tiên.
RUN cd /comfyui/custom_nodes/comfyui_controlnet_aux \
    && PYTHONPATH=/comfyui/custom_nodes/comfyui_controlnet_aux/src \
       python3 -c "from custom_controlnet_aux.open_pose import OpenposeDetector; OpenposeDetector.from_pretrained(); print('openpose annotator prefetched')" \
    || echo "WARN: không tải sẵn được trọng số OpenPose; sẽ tải khi dùng lần đầu"

# ControlNet OpenPose XL (HuggingFace, không cần token)
RUN mkdir -p /comfyui/models/controlnet && \
    curl -fL --retry 3 -o /comfyui/models/controlnet/OpenPoseXL2.safetensors \
    https://huggingface.co/thibaud/controlnet-openpose-sdxl-1.0/resolve/main/OpenPoseXL2.safetensors

# Model Civitai: danh sách Model Version ID, cách nhau bằng dấu cách (để trống = không tải)
ARG CHECKPOINT_IDS=""
ARG LORA_IDS=""
COPY civitai_get.sh /tmp/civitai_get.sh
RUN --mount=type=secret,id=civitai_token \
    chmod +x /tmp/civitai_get.sh && \
    for id in ${CHECKPOINT_IDS}; do /tmp/civitai_get.sh "$id" /comfyui/models/checkpoints; done && \
    for id in ${LORA_IDS};       do /tmp/civitai_get.sh "$id" /comfyui/models/loras;       done && \
    rm -f /tmp/civitai_get.sh

# Lớp bọc handler: web chỉ gửi prompt, endpoint tự dựng workflow (checkpoint, LoRA, hạ pixel).
# Handler gốc của worker-comfyui được giữ nguyên tại /handler_orig.py; start.sh vẫn gọi /handler.py.
RUN test -f /handler.py && mv /handler.py /handler_orig.py
COPY rof_handler.py /handler.py

# Entry point: tải model theo biến môi trường MODELS (xem rof-entry.sh) rồi chạy worker gốc
COPY rof-entry.sh /rof-entry.sh
RUN chmod +x /rof-entry.sh
CMD ["/rof-entry.sh"]

WORKDIR /
LABEL org.opencontainers.image.source="https://github.com/RageOfFire/pixel-runpod"
LABEL org.opencontainers.image.description="ComfyUI RunPod Serverless worker - pixel art (Civitai models baked at build)"
