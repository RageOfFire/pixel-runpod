#!/bin/bash
# Entry point: tải model theo biến môi trường MODELS, rồi chạy worker-comfyui gốc (/start.sh).
#
# Mỗi loại model một biến riêng; mỗi biến chứa một hoặc nhiều nguồn, cách nhau bằng dấu cách / dấu phẩy / xuống dòng:
#   CHECKPOINTS = 123456
#   LORAS       = 135931 234567 https://huggingface.co/user/repo/resolve/main/x.safetensors
#   CONTROLNETS = ...   (thư mục controlnet)
#   VAES        = ...   (thư mục vae)
#   nguồn = Civitai Model Version ID (số)  hoặc  URL tải trực tiếp (Civitai, HuggingFace, ...)
# MODELS (tuỳ chọn) = "thư_mục=nguồn ..." cho thư mục khác, ví dụ: upscale_models=https://...
# CIVITAI_TOKEN : API key Civitai (gửi cho civitai.com)
# HF_TOKEN      : token HuggingFace (gửi cho huggingface.co, cần với model gated/private)
#
# Có Network Volume -> model lưu ở /runpod-volume/models (tải một lần, các lần sau bỏ qua).
# Không có volume   -> lưu trong worker, tải lại mỗi lần worker khởi động (chậm, tốn tiền).
set -u
log() { echo "[rof] $*"; }

if [ -d /runpod-volume ]; then
  ROOT=/runpod-volume/models
else
  ROOT=/comfyui/models
  log "CẢNH BÁO: không thấy Network Volume (/runpod-volume) - model nằm trong worker và sẽ tải lại mỗi lần khởi động"
fi
STATE="$(dirname "$ROOT")/.rof"
mkdir -p "$ROOT" "$STATE/markers" "$STATE/tmp"
LOCK="$STATE/lock"

acquire() {
  local waited=0
  while ! mkdir "$LOCK" 2>/dev/null; do
    # khoá cũ hơn 60 phút -> coi như worker trước đã chết
    if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +60 2>/dev/null)" ]; then rm -rf "$LOCK"; continue; fi
    sleep 5; waited=$((waited + 5))
    if [ "$waited" -ge 3600 ]; then log "chờ khoá quá lâu, bỏ qua"; return 1; fi
  done
}
release() { rmdir "$LOCK" 2>/dev/null || true; }

fetch() {   # $1 = thư mục con của models/, $2 = URL hoặc Civitai version ID
  local folder="$1" val="$2" url key marker tmp name
  case "$val" in
    http://*|https://*) url="$val" ;;
    ''|*[!0-9]*) log "bỏ qua mục không hợp lệ: $folder=$val"; return 0 ;;
    *) url="https://civitai.com/api/download/models/$val" ;;
  esac
  key=$(printf '%s=%s' "$folder" "$url" | md5sum | cut -d' ' -f1)
  marker="$STATE/markers/$key"
  if [ -f "$marker" ]; then log "đã có: $folder <- $url"; return 0; fi

  acquire || return 0
  if [ -f "$marker" ]; then release; log "đã có (worker khác vừa tải): $folder <- $url"; return 0; fi

  local auth=()
  case "$url" in
    https://civitai.com/*|https://*.civitai.com/*) [ -n "${CIVITAI_TOKEN:-}" ] && auth=(-H "Authorization: Bearer $CIVITAI_TOKEN") ;;
    https://huggingface.co/*)                      [ -n "${HF_TOKEN:-}" ]      && auth=(-H "Authorization: Bearer $HF_TOKEN") ;;
  esac

  tmp=$(mktemp -d -p "$STATE/tmp")
  mkdir -p "$ROOT/$folder"
  log "tải $folder <- $url"
  if (cd "$tmp" && curl -fL -sS --retry 3 --retry-delay 5 -OJ ${auth[@]+"${auth[@]}"} "$url") \
     && [ "$(ls -A "$tmp" | wc -l)" -eq 1 ]; then
    name=$(ls "$tmp")
    mv "$tmp"/* "$ROOT/$folder"/ && touch "$marker" && log "xong: $folder/$name"
  else
    log "LỖI: tải thất bại ($folder <- $url). Kiểm tra ID/URL và token."
  fi
  rm -rf "$tmp"
  release
}

for spec in checkpoints:CHECKPOINTS loras:LORAS controlnet:CONTROLNETS vae:VAES; do
  folder="${spec%%:*}"; var="${spec##*:}"
  for v in $(printf '%s' "${!var:-}" | tr ',\n\r' '   '); do fetch "$folder" "$v"; done
done

for item in $(printf '%s' "${MODELS:-}" | tr ',\n\r' '   '); do
  case "$item" in
    *=*) fetch "${item%%=*}" "${item#*=}" ;;
    *)   log "bỏ qua (thiếu dấu '='): $item" ;;
  esac
done

if [ -x /start.sh ]; then
  log "khởi động worker"
  exec /start.sh
fi
log "LỖI: không tìm thấy /start.sh trong image gốc"
exit 1
