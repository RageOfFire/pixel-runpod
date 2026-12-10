#!/bin/bash
# Dùng: civitai_get.sh <version_id> <thư mục đích>   (token đọc từ /run/secrets/civitai_token)
set -euo pipefail
id="$1"; dest="$2"
mkdir -p "$dest"
tok=""; [ -s /run/secrets/civitai_token ] && tok="$(cat /run/secrets/civitai_token)"
tmp="$(mktemp -d)"; cd "$tmp"
echo "[civitai] tải version $id"
curl -fL --retry 3 -OJ ${tok:+-H "Authorization: Bearer $tok"} \
  "https://civitai.com/api/download/models/$id"
ls -la
mv ./* "$dest"/
