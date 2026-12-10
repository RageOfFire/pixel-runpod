#!/bin/bash
# Khởi động Pod: tải model lần đầu (idempotent) rồi chạy ComfyUI.
# Biến môi trường: CIVITAI_TOKEN, CHECKPOINT_VERSION_ID, LORA_VERSION_IDS, CONTROLNET_URL (tuỳ chọn)
set -u

# Giữ SSH/Jupyter/web terminal của template RunPod nếu có
if [ -x /start.sh ]; then /start.sh & fi

MODELS=/workspace/models
mkdir -p "$MODELS"/{checkpoints,loras,controlnet,vae} /workspace/output /workspace/.markers

civitai_download() {   # $1 = version id, $2 = thư mục đích
  local id="$1" dir="$2" marker="/workspace/.markers/civitai_$1"
  [ -f "$marker" ] && { echo "[skip] civitai $id đã có"; return 0; }
  local tmp; tmp=$(mktemp -d)
  echo "[get] civitai $id -> $dir"
  if (cd "$tmp" && curl -fL -OJ ${CIVITAI_TOKEN:+-H "Authorization: Bearer $CIVITAI_TOKEN"} \
        "https://civitai.com/api/download/models/$id"); then
    mv "$tmp"/* "$dir"/ && touch "$marker"
  else
    echo "[loi] tải civitai $id thất bại (kiểm tra ID / token)"
  fi
  rm -rf "$tmp"
}

[ -n "${CHECKPOINT_VERSION_ID:-}" ] && civitai_download "$CHECKPOINT_VERSION_ID" "$MODELS/checkpoints"
for id in ${LORA_VERSION_IDS:-}; do civitai_download "$id" "$MODELS/loras"; done

CN_URL="${CONTROLNET_URL:-https://huggingface.co/thibaud/controlnet-openpose-sdxl-1.0/resolve/main/OpenPoseXL2.safetensors}"
CN_FILE="$MODELS/controlnet/$(basename "$CN_URL")"
[ -f "$CN_FILE" ] || curl -fL -o "$CN_FILE" "$CN_URL" || echo "[loi] tải ControlNet thất bại"

cd /opt/ComfyUI
exec python main.py --listen 0.0.0.0 --port 8188 --output-directory /workspace/output
