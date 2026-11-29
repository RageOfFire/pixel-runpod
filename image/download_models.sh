#!/usr/bin/env bash
# Download models listed in $MODEL_URLS before ComfyUI starts.
#
# MODEL_URLS: entries separated by ";" or newlines, each "subdir|filename|url"
#   e.g. checkpoints|sd_xl_base_1.0.safetensors|https://huggingface.co/.../x.safetensors
#   "filename" may be empty (taken from the URL).
#
# Optional env:
#   HF_TOKEN            Bearer token for huggingface.co URLs
#   CIVITAI_TOKEN       Bearer token for civitai.com URLs
#   MODEL_STRICT        "true" (default) = exit 1 if any download fails
#   COMFY_MODELS_DIR    default /comfyui/models
#   VOLUME_DIR          default /runpod-volume (Network Volume mount)
#
# If a Network Volume is mounted, files are stored on it (persist across
# workers) and symlinked into ComfyUI's models dir.
set -uo pipefail

COMFY_MODELS_DIR="${COMFY_MODELS_DIR:-/comfyui/models}"
VOLUME_DIR="${VOLUME_DIR:-/runpod-volume}"
MODEL_STRICT="${MODEL_STRICT:-true}"
log() { echo "download_models: $*"; }

if [ -z "${MODEL_URLS:-}" ]; then
  log "MODEL_URLS is empty, nothing to download"
  exit 0
fi

if [ -d "$VOLUME_DIR" ] && [ -w "$VOLUME_DIR" ]; then
  STORE_DIR="$VOLUME_DIR/models"
  log "Network Volume detected, storing models in $STORE_DIR"
else
  STORE_DIR="$COMFY_MODELS_DIR"
  log "No Network Volume, storing models in $STORE_DIR (re-downloaded on every cold start)"
fi

fail=0
while IFS= read -r entry; do
  entry="$(echo "$entry" | xargs)"          # trim
  [ -z "$entry" ] && continue
  IFS='|' read -r subdir filename url <<<"$entry"
  subdir="$(echo "${subdir:-}" | xargs)"; filename="$(echo "${filename:-}" | xargs)"; url="$(echo "${url:-}" | xargs)"

  if [ -z "$subdir" ] || [ -z "$url" ]; then
    log "invalid entry (need subdir|filename|url): $entry"; fail=1; continue
  fi
  case "$subdir" in /*|*..*) log "invalid subdir: $subdir"; fail=1; continue;; esac
  [ -z "$filename" ] && filename="$(basename "${url%%\?*}")"
  filename="$(basename "$filename")"

  dest_dir="$STORE_DIR/$subdir"; dest="$dest_dir/$filename"
  mkdir -p "$dest_dir"

  if [ -s "$dest" ]; then
    log "exists, skipping: $subdir/$filename"
  else
    headers=()
    case "$url" in
      *huggingface.co*) [ -n "${HF_TOKEN:-}" ] && headers=(--header="Authorization: Bearer ${HF_TOKEN}");;
      *civitai.com*)    [ -n "${CIVITAI_TOKEN:-}" ] && headers=(--header="Authorization: Bearer ${CIVITAI_TOKEN}");;
    esac
    log "downloading: $subdir/$filename"
    if wget -q --show-progress --progress=dot:giga -c --tries=3 --timeout=60 \
         "${headers[@]}" -O "$dest.part" "$url"; then
      mv "$dest.part" "$dest"
    else
      log "FAILED: $url"; rm -f "$dest.part"; fail=1; continue
    fi
  fi

  # Make it visible to ComfyUI regardless of extra_model_paths.yaml
  if [ "$STORE_DIR" != "$COMFY_MODELS_DIR" ]; then
    mkdir -p "$COMFY_MODELS_DIR/$subdir"
    ln -sf "$dest" "$COMFY_MODELS_DIR/$subdir/$filename"
  fi
done <<<"$(echo "$MODEL_URLS" | tr ';' '\n')"

if [ "$fail" -ne 0 ] && [ "$MODEL_STRICT" = "true" ]; then
  log "one or more downloads failed (MODEL_STRICT=true), aborting"
  exit 1
fi
log "done"
