# ── ComfyUI cho RunPod *Pod* (chạy liên tục) để dùng với Aseprite ──
# Model KHÔNG bake vào image: lần đầu tải về Network Volume (/workspace) bằng rof-start.sh
ARG BASE_IMAGE=runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04
FROM ${BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
      git curl wget libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git /opt/ComfyUI \
    && pip install -r /opt/ComfyUI/requirements.txt

WORKDIR /opt/ComfyUI/custom_nodes
RUN git clone --depth 1 https://github.com/ltdrdata/ComfyUI-Manager.git \
    && git clone --depth 1 https://github.com/dimtoneff/ComfyUI-PixelArt-Detector.git \
    && git clone --depth 1 https://github.com/Fannovel16/comfyui_controlnet_aux.git \
    && for d in */; do \
         if [ -f "$d/requirements.txt" ]; then pip install -r "$d/requirements.txt" || true; fi; \
       done

COPY extra_model_paths.yaml /opt/ComfyUI/extra_model_paths.yaml
COPY rof-start.sh /opt/rof-start.sh
RUN chmod +x /opt/rof-start.sh

WORKDIR /opt/ComfyUI
EXPOSE 8188
LABEL org.opencontainers.image.source="https://github.com/RageOfFire/rof-pixel-docker"
LABEL org.opencontainers.image.description="ComfyUI RunPod Pod - pixel art + Aseprite"
CMD ["/opt/rof-start.sh"]
