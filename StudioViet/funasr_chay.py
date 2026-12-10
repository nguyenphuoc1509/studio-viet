# -*- coding: utf-8 -*-
"""Chay FunASR trong tien trinh rieng (de co the dat gioi han thoi gian). In tien trinh ra stdout."""
import json
import sys

from pathlib import Path

CHI_TAI = "--chi-tai" in sys.argv
CO = Path(__file__).resolve().parent / ".funasr_ok"
if not CHI_TAI:
    wav, ra = sys.argv[1], sys.argv[2]
print("Nạp thư viện FunASR...", flush=True)
import torch
from funasr import AutoModel

thiet_bi = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Nạp model Paraformer-zh trên {thiet_bi} (lần đầu tải ~1GB từ ModelScope)...", flush=True)
m = AutoModel(model="paraformer-zh", vad_model="fsmn-vad", punc_model="ct-punc", spk_model="cam++",
              device=thiet_bi, disable_update=True)
CO.write_text("ok", encoding="utf-8")
if CHI_TAI:
    print("ĐÃ TẢI XONG model tiếng Trung. Từ giờ Studio Việt dùng Paraformer.", flush=True)
    sys.exit(0)
print("Nạp xong, đang nhận dạng...", flush=True)
kq = m.generate(input=wav, batch_size_s=300, sentence_timestamp=True)
ds = (kq[0] if kq else {}).get("sentence_info") or []
out = []
for i, c in enumerate(ds):
    t = (c.get("sentence") or c.get("text") or "").strip()
    bd = float(c.get("start", 0)) / 1000
    kt = c.get("end")
    kt = float(kt) / 1000 if kt is not None else (float(ds[i + 1]["start"]) / 1000 if i + 1 < len(ds) else bd + 4)
    if t and kt > bd:
        out.append({"bd": round(bd, 2), "kt": round(kt, 2), "goc": t, "viet": "", "nguoi": c.get("spk")})
with open(ra, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
print(f"Xong: {len(out)} câu", flush=True)
