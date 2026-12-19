# pixel-runpod

Docker image cho **RunPod Serverless** tạo **sprite / animation pixel art bằng AI**: ComfyUI chạy trên GPU thuê theo giây, model tải từ **Civitai** (hoặc URL bất kỳ) **khi worker khởi động**, lưu trên Network Volume, điều khiển pose bằng **ControlNet OpenPose XL**, hạ về pixel thật bằng **PixelArt-Detector**, chỉnh cuối trong **Aseprite**.

Image được build bằng GitHub Actions và đẩy lên **GitHub Container Registry**: `ghcr.io/rageoffire/pixel-runpod`

```
├── serverless/
│   ├── Dockerfile         ← worker-comfyui + nodes + ControlNet (image nhẹ)
│   ├── rof-entry.sh       ← khi worker khởi động: tải model theo biến môi trường MODELS
│   └── civitai_get.sh     ← (tuỳ chọn) bake model Civitai vào image lúc build
├── tools/run_workflow.py  ← gọi endpoint từ máy bạn, lưu ảnh ra file
└── .github/workflows/docker-publish.yml
```

---

## 1. Tài nguyên & tài khoản cần có

| Thứ cần | Dùng để | Lấy ở đâu |
| --- | --- | --- |
| Tài khoản **GitHub** | Chạy Actions, lưu image trên ghcr.io | github.com |
| Tài khoản **RunPod** + nạp credit | Thuê GPU Serverless | runpod.io |
| **RunPod API key** | Gọi endpoint | RunPod → Settings → API Keys |
| Tài khoản **Civitai** + **API key** | Tải checkpoint/LoRA (nhiều model yêu cầu đăng nhập) | Civitai → Account Settings → API Keys |
| **Model Version ID** của checkpoint và LoRA | Biết tải model nào | Trang model Civitai → chuột phải nút **Download** → Copy link; số cuối của `https://civitai.com/api/download/models/<ID>` là Version ID |
| **ComfyUI** (chạy local, để dựng workflow) | Xuất `workflow_api.json` | github.com/comfyanonymous/ComfyUI |
| **Aseprite** (tuỳ chọn) | Chỉnh sprite, ghép animation | aseprite.org |
| Python 3.8+ | Chạy `tools/run_workflow.py` | python.org |

**Model gợi ý** (tự kiểm tra giấy phép và Version ID trên Civitai trước khi dùng):

- Checkpoint SDXL: Illustrious-XL hoặc Pony Diffusion V6 XL.
- LoRA pixel art: Pixel Art XL (nerijs), thêm 1 LoRA pixel art/sprite khác nếu cần.
- ControlNet OpenPose XL: **đã tải sẵn** trong image (HuggingFace `thibaud/controlnet-openpose-sdxl-1.0`).

**Cấu hình endpoint RunPod** (SDXL + ControlNet):

| | Tối thiểu | Khuyến nghị |
| --- | --- | --- |
| GPU NVIDIA (CUDA 12.x) | 16 GB VRAM | 24 GB (RTX 3090 / 4090 / L4 / A5000) |
| Container disk | 20 GB | 30 GB |
| Network Volume (nên có) | 30 GB | 50 GB (cùng region với endpoint) |

Chi phí đổi theo thời điểm, xem trang giá RunPod. Serverless chỉ tính tiền khi có job chạy.

---

## 2. Thiết lập repo (làm một lần)

1. GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**
   - Tên: `CIVITAI_TOKEN`, giá trị: API key Civitai.
2. Settings → **Actions → General → Workflow permissions**: chọn *Read and write permissions* (để đẩy image lên ghcr.io).
3. Để RunPod kéo được image: đặt package ở chế độ **Public**, hoặc tạo PAT chỉ có scope `read:packages` rồi thêm vào RunPod → Settings → Container Registry Auth (registry `ghcr.io`, username `RageOfFire`, password là PAT đó).

---

## 3. Build image (nhẹ, không chứa model)

**Actions → Build & Push Serverless image to GHCR → Run workflow**, để trống `checkpoint_ids` và `lora_ids`.

| Input | Ví dụ | Ý nghĩa |
| --- | --- | --- |
| `checkpoint_ids`, `lora_ids` | *(để trống)* | Chỉ điền nếu muốn **bake** model vào image (không khuyến nghị, xem mục 3b) |
| `base_tag` | `5.1.0-base` | Tag [worker-comfyui](https://github.com/runpod-workers/worker-comfyui/releases) |
| `image_tag` | `v1` | Tag của image đầu ra |

> Khi push lên `main`, workflow tự build tag `base` (không model). Bạn có thể dùng luôn tag này: `ghcr.io/rageoffire/pixel-runpod:base`.

Sau khi build, workflow kiểm tra image có `/start.sh` của worker gốc và `/rof-entry.sh`. Nếu bước đó đỏ, **đừng deploy** và gửi log cho mình.

## 4. Tạo endpoint, đưa link model vào RunPod

1. **Storage → New Network Volume** (30–50 GB), chọn region có GPU bạn cần.
2. **Serverless → New Endpoint**:
   - Container Image: `ghcr.io/rageoffire/pixel-runpod:base` (hoặc tag bạn build)
   - GPU ≥ 16 GB VRAM (khuyến nghị 24 GB), Active Workers = 0
   - **Advanced → Select Network Volume**: chọn volume ở bước 1
3. **Environment Variables** của endpoint:

| Biến | Ví dụ | Ý nghĩa |
| --- | --- | --- |
| `CHECKPOINTS` | `123456` | Checkpoint (thư mục `checkpoints`) |
| `LORAS` | `135931 234567` | LoRA (thư mục `loras`) |
| `CONTROLNETS` | *(tuỳ chọn)* | ControlNet thêm (thư mục `controlnet`); OpenPose XL đã có sẵn trong image |
| `VAES` | *(tuỳ chọn)* | VAE (thư mục `vae`) |
| `CIVITAI_TOKEN` | API key Civitai | Gửi cho civitai.com khi tải |
| `HF_TOKEN` | *(tuỳ chọn)* | Cần nếu tải model HuggingFace gated/private |
| `MODELS` | `upscale_models=https://...` | *(tuỳ chọn)* Cho thư mục khác, dạng `thư_mục=nguồn` |

**Cú pháp**

- Mỗi biến chứa một hoặc nhiều nguồn, cách nhau bằng dấu cách, dấu phẩy hoặc xuống dòng.
- Mỗi nguồn là **Civitai Model Version ID** (số `modelVersionId` trong URL trang model) hoặc **URL tải trực tiếp** bất kỳ (Civitai, HuggingFace, ...).
- Ví dụ `LORAS`: `135931 234567 https://huggingface.co/user/repo/resolve/main/my_lora.safetensors`

**Cách hoạt động**
- Lần đầu worker khởi động, nó tải model vào Network Volume (`/runpod-volume/models/...`) rồi mới nhận job. Lần này sẽ **lâu** (vài phút, tuỳ dung lượng và tốc độ mạng).
- Các lần sau, model đã có trên volume nên tự bỏ qua. Nhiều worker khởi động cùng lúc sẽ chờ nhau, không tải trùng.
- Muốn đổi model: sửa các biến trên (`CHECKPOINTS`, `LORAS`, ...), không cần build lại. Model cũ vẫn nằm trên volume (xóa tay nếu muốn dọn).
- Tên file model trong ComfyUI là tên Civitai/HF đặt; xem log worker (dòng `[rof] xong: loras/ten_file.safetensors`) để biết tên chính xác khi viết workflow.
- **Không gắn volume** thì model nằm trong worker và bị tải lại **mỗi lần** worker khởi động. Rất chậm và tốn tiền, nên luôn gắn volume.

### Chế độ prompt: web chỉ gửi prompt, endpoint tự dùng model và LoRA

Image thay `/handler.py` của worker gốc bằng `rof_handler.py` (bản gốc giữ ở `/handler_orig.py`). Nhờ vậy endpoint nhận input rất gọn và tự dựng workflow từ file model có sẵn:

```json
{"input": {"prompt": "a knight, side view", "negative_prompt": "blurry", "seed": 123, "size": "pixel64", "ratio": "3:4"}}
```

Chỉ `prompt` là bắt buộc. Có `workflow` trong input thì worker gốc xử lý nguyên như cũ.

**4 chế độ (`mode`):**

| `mode` | Ảnh mẫu cần gửi | Việc làm |
| --- | --- | --- |
| `generate` (mặc định) | không | Tạo ảnh theo `ratio` |
| `detail` | `image` | img2img từ ảnh mẫu (mức thay đổi thấp) để thêm hoặc đổi chi tiết |
| `pose` | `image`, tuỳ chọn `pose_image` | img2img từ ảnh nhân vật, có `pose_image` thì dùng ControlNet OpenPose để đổi tư thế |
| `duo` | `image` và `image2`, tuỳ chọn `pose_image` | Ghép hai nhân vật cạnh nhau thành một ảnh nền, rồi img2img (kèm OpenPose nếu có `pose_image`) |
| `sheet` | `image` và `pose_sheet` (+ `cols`, `rows`, `frames`) | **Animation**: cả bộ frame trong **một** ảnh sprite sheet (xem bên dưới) |

Các trường khác: `ratio` (`1:1`, `3:4`, `4:3`, `2:3`, `3:2`, `9:16`, `16:9`; bỏ trống = theo ảnh mẫu, `duo` = `3:2`, `generate` = `1:1`), `strength` (0–1, mức thay đổi so với ảnh mẫu, thấp = giữ nhiều), `pose_is_skeleton` (`true` nếu `pose_image` đã là ảnh khung xương OpenPose nền đen), `size` (`pixel64` hoặc `default`). Không có `mode` nhưng có `image` thì coi như `detail` (như phiên bản trước).

**Chế độ `sheet` (animation trong một ảnh):** gửi `image` (nhân vật) và `pose_sheet` (một ảnh lưới `cols × rows` ô, mỗi ô là pose của một frame, đọc trái → phải, trên → dưới). Endpoint lát **cùng một nhân vật** vào từng ô của lưới rồi img2img kèm ControlNet OpenPose theo lưới pose, nên cả bộ frame được sinh trong **một lần**, nhân vật nhất quán hơn nhiều so với chạy từng frame. `frames` (mặc định `cols × rows`) là số ô thật sự dùng; ô thừa để trắng. Chỉ có `frames` thì lưới tự suy ra (ví dụ 8 → 4×2). Tối đa 16 ô, mỗi chiều ≤ 8; cạnh ô là bội số của 64 (tối đa 512) và ảnh sheet không vượt 1536 px mỗi chiều. `size: "pixel64"` cho ảnh có kích thước `(cols × 64) × (rows × 64)`, mỗi ô đúng 64×64, chia đều nên cắt frame không bị lệch. `pose_sheet` được **kéo giãn** đúng kích thước sheet nên cols/rows phải khớp với lưới thật của ảnh pose; `pose_is_skeleton: true` nếu các ô đã là khung xương nền đen. Kết quả có thêm khoá `sheet` (`cols`, `rows`, `frames`, `cell`) để cắt frame.

**Giới hạn cần biết:** SDXL không "hiểu" ảnh mẫu như các model chỉnh ảnh. Nhân vật được giữ lại nhờ `strength` thấp (ảnh mẫu còn nhiều) và nhờ LoRA nhân vật; `strength` cao cho phép đổi pose nhiều nhưng nhân vật dễ lệch. Hãy chỉnh `strength` cho tới khi cân bằng. Ảnh mẫu có nền trong suốt sẽ được đặt lên nền trắng; sprite nhỏ (≤256 px) được phóng bằng nearest-neighbor để giữ pixel. Chế độ `duo` chất lượng kém ổn định nhất, nên thử nhiều seed.

**Model nào được dùng (tự động):**
- **Checkpoint:** file đầu tiên trong `models/checkpoints`, hoặc file có tên khớp `CHECKPOINT_NAME`.
- **LoRA:** **mọi** file trong `models/loras` (độ mạnh `LORA_STRENGTH`, mặc định 1.0). Muốn chọn riêng hoặc đặt độ mạnh từng LoRA, dùng `LORA_STACK`, ví dụ `pixel-art:0.8, other:0.5` (khớp theo tên file, không cần gõ đủ).
- **ControlNet:** file có chữ `openpose` trong `models/controlnet` (image đã tải sẵn OpenPose XL), hoặc `CONTROLNET_NAME`.
- Tên file lấy từ chính file đã tải, nên bạn **không cần chép tên file sang nơi khác**.

**Biến môi trường tuỳ chọn trên endpoint:**

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `CHECKPOINT_NAME` | file đầu tiên | Chọn checkpoint khi có nhiều file |
| `LORA_STACK` | mọi LoRA có sẵn | `ten[:do_manh], ...` |
| `LORA_STRENGTH` | `1.0` | Độ mạnh mặc định của LoRA |
| `CONTROLNET_NAME` | file có `openpose` | Chọn ControlNet |
| `CONTROL_STRENGTH` | `0.9` | Độ mạnh ControlNet |
| `POSE_STRENGTH`, `DETAIL_STRENGTH`, `DUO_STRENGTH`, `SHEET_STRENGTH` | `0.75`, `0.45`, `0.8`, `0.8` | Mức thay đổi mặc định của từng chế độ |
| `SHEET_PREFIX` | `character sprite sheet, the same character in every frame, evenly spaced grid, plain white background` | Ghép vào đầu prompt ở chế độ `sheet` |
| `SHEET_NEGATIVE` | `cropped, overlapping characters, merged characters, text, watermark` | Ghép vào negative prompt ở chế độ `sheet` |
| `IMG2IMG_DENOISE` | `0.65` | Mức thay đổi khi có `image` mà không có `mode` |
| `PROMPT_PREFIX` | *(trống)* | Ghép vào đầu prompt, ví dụ `pixel art, game sprite,` hoặc từ kích hoạt LoRA |
| `NEGATIVE_PREFIX` | *(trống)* | Ghép vào đầu negative prompt |
| `DEFAULT_SIZE` | `default` | `pixel64` = hạ pixel khi request không nói gì |
| `PIXEL_SIZE` | `64` | Cạnh **dài** của ảnh pixel đầu ra (cạnh ngắn theo tỷ lệ, ví dụ 3:4 → 48×64) |
| `PIXEL_SOURCE_SIZE` | `1024` | Kích thước ảnh nguồn khi hạ pixel (512–1536; 1024 = bảng chuẩn SDXL ~1 MP) |
| `PIXEL_SCALE_METHOD` | `nearest-exact` | `nearest-exact`, `bilinear`, `area`, `bicubic`, `lanczos` |
| `STEPS`, `CFG`, `SAMPLER`, `SCHEDULER` | `25`, `7`, `euler`, `normal` | Tham số sampler |

Ảnh đầu ra được hạ pixel **ngay trong workflow** (có `crop: center` để không bị méo), nên ảnh trả về chỉ vài KB. Lỗi về model hoặc ảnh (thiếu checkpoint, `LORA_STACK` sai tên, thiếu ảnh mẫu, ảnh hỏng) được trả về rõ ràng kèm gợi ý.

### 3b. (Tuỳ chọn) Bake model vào image
Nếu bạn vẫn muốn model nằm sẵn trong image (không cần volume), thêm secret `CIVITAI_TOKEN` trên GitHub và nhập `checkpoint_ids`/`lora_ids` khi chạy workflow. Image sẽ nặng thêm vài GB và build lâu hơn.

## 5. Gọi API

Dựng workflow trong ComfyUI chạy local: bật *Dev mode options* → **Save (API Format)** để lấy `workflow_api.json`. Tên checkpoint/LoRA trong workflow phải khớp tên file đã tải trong image. Sau đó:

```bash
export RUNPOD_API_KEY=...
export RUNPOD_ENDPOINT_ID=...
python tools/run_workflow.py workflow_api.json -o out/
```

Hoặc gọi trực tiếp: `POST https://api.runpod.ai/v2/<ENDPOINT_ID>/runsync` với header `Authorization: Bearer <API_KEY>` và body `{"input": {"workflow": { ...workflow_api.json... }}}`.

> Aseprite không gọi trực tiếp được endpoint Serverless (cần API key và định dạng `/run`). Quy trình thực tế: vẽ pose trong Aseprite → xuất PNG → chạy `run_workflow.py` → nhập ảnh kết quả lại Aseprite.

---

## 6. Quy trình animation pixel art

1. **Canvas & pose:** tạo sprite 64×64 hoặc 128×128 trong Aseprite; mỗi frame (1–8) vẽ một hình que/mannequin làm pose tham chiếu.
2. **Workflow ComfyUI:** checkpoint + LoRA pixel art (strength 0.8–1.0) → ControlNet OpenPose (ảnh pose từ Aseprite). **Khóa seed** (`fixed`), giữ nguyên prompt và LoRA, chỉ đổi ảnh pose để nhân vật nhất quán giữa các frame.
3. **Hạ pixel:** đưa kết quả qua node **PixelArt-Detector** (hoặc `Sprite → Sprite Size` với Nearest-Neighbor trong Aseprite).
4. **Palette:** áp một bảng màu `.gpl` cố định cho mọi frame (`Sprite → Color Mode → Indexed`) để không bị nhấp nháy màu.

---

## 7. Xử lý sự cố

| Triệu chứng | Nguyên nhân thường gặp |
| --- | --- |
| Log worker có `LỖI: tải thất bại` | Sai ID/URL, thiếu `CIVITAI_TOKEN`/`HF_TOKEN`, hoặc model yêu cầu đồng ý điều khoản trên trang Civitai |
| Log worker có `CẢNH BÁO: không thấy Network Volume` | Endpoint chưa gắn Network Volume |
| Worker không bao giờ sẵn sàng | Đang tải model lớn lần đầu; xem log, hoặc tăng timeout khởi tạo nếu RunPod có giới hạn |
| Build (bake model) lỗi 401/403 / hết dung lượng | Thiếu secret `CIVITAI_TOKEN` hoặc quá nhiều model trong image |
| RunPod không pull được image | Package `ghcr.io` đang private mà chưa thêm Container Registry Auth |
| ComfyUI báo không thấy model | Tên file trong workflow khác tên file thật (xem log build) |
| Job chạy lâu ở lần đầu | Cold start: worker phải kéo image và (lần đầu) tải model; dùng FlashBoot hoặc Active Workers ≥ 1 |

## 8. Bảo mật

- **Không dán token vào chat, commit hay Dockerfile.** Dùng GitHub Secrets / RunPod Secrets.
- Token Civitai/HuggingFace đặt trong **Environment Variables của endpoint RunPod** (hoặc RunPod Secrets), không nằm trong image hay repo.
- File `.env*` đã nằm trong `.gitignore`.

## Tham khảo

- [worker-comfyui](https://github.com/runpod-workers/worker-comfyui) · [releases](https://github.com/runpod-workers/worker-comfyui/releases)
- [ComfyUI-PixelArt-Detector](https://github.com/dimtoneff/ComfyUI-PixelArt-Detector) · [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux)
- [ControlNet OpenPose SDXL](https://huggingface.co/thibaud/controlnet-openpose-sdxl-1.0)
