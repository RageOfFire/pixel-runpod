#!/usr/bin/env python3
"""Gọi endpoint RunPod Serverless với một workflow ComfyUI (định dạng API JSON) và lưu ảnh ra file.

Dùng:
  export RUNPOD_API_KEY=...        # RunPod -> Settings -> API Keys
  export RUNPOD_ENDPOINT_ID=...    # ID endpoint serverless
  python tools/run_workflow.py workflow_api.json -o out/

Chỉ dùng thư viện chuẩn Python 3.8+.
"""
import argparse, base64, json, os, sys, time, urllib.request


def call(url, key, body=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workflow", help="File workflow_api.json (Export (API) từ ComfyUI)")
    ap.add_argument("-o", "--out", default="out")
    a = ap.parse_args()

    key, ep = os.environ.get("RUNPOD_API_KEY"), os.environ.get("RUNPOD_ENDPOINT_ID")
    if not key or not ep:
        sys.exit("Thiếu RUNPOD_API_KEY hoặc RUNPOD_ENDPOINT_ID")

    wf = json.load(open(a.workflow, encoding="utf-8"))
    base = f"https://api.runpod.ai/v2/{ep}"
    job = call(f"{base}/run", key, {"input": {"workflow": wf}})
    jid = job["id"]
    print("job", jid)

    while True:
        st = call(f"{base}/status/{jid}", key)
        if st["status"] in ("COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"):
            break
        print(st["status"], end="\r")
        time.sleep(2)

    if st["status"] != "COMPLETED":
        sys.exit(json.dumps(st, indent=2, ensure_ascii=False))

    os.makedirs(a.out, exist_ok=True)
    images = (st.get("output") or {}).get("images", [])
    for i, im in enumerate(images):
        name = im.get("filename") or f"frame_{i:03d}.png"
        data = im.get("data", "")
        if data.startswith("data:"):
            data = data.split(",", 1)[1]
        open(os.path.join(a.out, name), "wb").write(base64.b64decode(data))
        print("saved", name)
    if not images:
        print(json.dumps(st.get("output"), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
