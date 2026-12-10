# -*- coding: utf-8 -*-
"""
Studio Viet - loi xu ly: thuyet minh + vietsub cho FILE VIDEO CO SAN tren may.
Cac buoc (moi buoc nap model -> xong giai phong VRAM, vua RTX 3070 Ti 8GB):
  1. ffmpeg tach am thanh
  2. Whisper large-v3-turbo nhan dang loi (zh/en/...) kem thoi gian
  3. Dich sang tieng Viet: Ollama (qwen3, tu nhien, gon theo thoi luong) hoac opus-mt (du phong)
  4. Xuat .srt
  5. (tuy chon) Demucs tach loi goc, giu nhac nen
  6. (tuy chon) VieNeu doc thuyet minh bang giong clone, khop tung cau
  7. Tron am, xuat MP4 (gan cung phu de neu chon) bang NVENC
"""
import gc
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

GOC = Path(__file__).resolve().parent
VOICE = GOC.parent / "VoiceAI-Local"
sys.path.insert(0, str(VOICE))

SR_ASR = 16000
SR_RA = 48000
KY_TU_GIAY = 15.0  # toc do doc tieng Viet thoai mai ~15 ky tu/giay


def log(cb, s):
    print(s)
    if cb:
        cb(s)


def don_vram():
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def ffmpeg() -> str:
    f = shutil.which("ffmpeg")
    if not f:
        raise RuntimeError("Chua co ffmpeg. Chay lai 1_CaiDat.bat (hoac mo cua so moi sau khi cai).")
    return f


def chay(cmd: list[str], cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"Loi lenh: {' '.join(cmd[:3])}...\n{r.stderr[-1500:]}")
    return r


def tach_am(video: Path, ra: Path, sr: int, kenh: int):
    chay([ffmpeg(), "-y", "-i", str(video), "-vn", "-ac", str(kenh), "-ar", str(sr), "-c:a", "pcm_s16le", str(ra)])


def doc_wav(p: Path):
    import soundfile as sf
    a, sr = sf.read(str(p), dtype="float32", always_2d=True)
    return a, sr


def ghi_wav(p: Path, a: np.ndarray, sr: int):
    import soundfile as sf
    sf.write(str(p), a, sr, subtype="PCM_16")


def thong_tin_video(video: Path) -> dict:
    ffprobe = shutil.which("ffprobe") or ffmpeg().replace("ffmpeg", "ffprobe")
    r = chay([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
              "stream=width,height:format=duration", "-of", "json", str(video)])
    j = json.loads(r.stdout)
    st = (j.get("streams") or [{}])[0]
    return {"w": st.get("width", 1920), "h": st.get("height", 1080),
            "dai": float(j.get("format", {}).get("duration", 0) or 0)}

# ------------------------------------------------------------------ 2. nhan dang

def nhan_dang(wav16: Path, ngon_ngu: str, cb=None) -> list[dict]:
    import torch
    from transformers import pipeline
    log(cb, "Nap Whisper large-v3-turbo (lan dau tai ~1.6GB)...")
    gpu = torch.cuda.is_available()
    asr = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3-turbo",
                   torch_dtype=torch.float16 if gpu else torch.float32, device=0 if gpu else -1)
    a, _ = doc_wav(wav16)
    a = a.mean(axis=1)
    kw = {"task": "transcribe"}
    if ngon_ngu != "auto":
        kw["language"] = ngon_ngu
    log(cb, "Dang nhan dang loi noi...")
    kq = asr({"raw": a, "sampling_rate": SR_ASR}, return_timestamps=True, chunk_length_s=30,
             batch_size=8, generate_kwargs=kw)
    tong = len(a) / SR_ASR
    doan = []
    for c in kq.get("chunks", []):
        bd, kt = c["timestamp"]
        bd = float(bd or 0.0)
        kt = float(kt) if kt is not None else min(bd + 5, tong)
        t = c["text"].strip()
        if t and kt > bd:
            doan.append({"bd": round(bd, 2), "kt": round(kt, 2), "goc": t, "viet": ""})
    del asr
    don_vram()
    return gop_doan(doan)


def gop_doan(doan: list[dict], toi_thieu=1.2, toi_da=8.0) -> list[dict]:
    """Gop cac manh qua ngan lien nhau de cau dich tu nhien hon."""
    kq = []
    for d in doan:
        if kq and (d["bd"] - kq[-1]["kt"]) < 0.3 and (kq[-1]["kt"] - kq[-1]["bd"]) < toi_thieu \
                and (d["kt"] - kq[-1]["bd"]) <= toi_da:
            kq[-1]["kt"] = d["kt"]
            kq[-1]["goc"] += (" " if re.search(r"[A-Za-z]$", kq[-1]["goc"]) else "") + d["goc"]
        else:
            kq.append(dict(d))
    return kq

# ------------------------------------------------------------------ 3. dich

def ollama_co(model: str) -> bool:
    try:
        import requests
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=3)
        ten = {m["name"] for m in r.json().get("models", [])}
        return model in ten or f"{model}:latest" in ten
    except Exception:
        return False


def dich_ollama(doan: list[dict], model: str, phong_cach: str, cb=None) -> None:
    import requests
    he_thong = ("Bạn là biên dịch viên thuyết minh video chuyên nghiệp sang tiếng Việt. "
                "Dịch tự nhiên như người Việt nói, đúng ngữ cảnh, giữ tên riêng hợp lý. "
                f"Phong cách: {phong_cach}. Mỗi câu PHẢI ngắn hơn hoặc bằng số ký tự 'toi_da' "
                "để đọc kịp trong thời lượng gốc; được rút gọn ý nhưng không bỏ thông tin chính. "
                'Chỉ trả về JSON dạng {"ket_qua":[{"id":..,"viet":".."}]}.')
    lo = 12
    for i in range(0, len(doan), lo):
        phan = doan[i:i + lo]
        # gui kem 3 cau truoc de giu ngu canh
        ngu_canh = [d["goc"] for d in doan[max(0, i - 3):i]]
        vao = [{"id": i + j, "goc": d["goc"], "toi_da": max(8, int((d["kt"] - d["bd"]) * KY_TU_GIAY))}
               for j, d in enumerate(phan)]
        noi_dung = json.dumps({"ngu_canh_truoc": ngu_canh, "can_dich": vao}, ensure_ascii=False)
        for _ in range(2):
            try:
                r = requests.post("http://127.0.0.1:11434/api/chat", timeout=300, json={
                    "model": model, "stream": False, "format": "json", "think": False,
                    "options": {"temperature": 0.3},
                    "messages": [{"role": "system", "content": he_thong},
                                 {"role": "user", "content": noi_dung}]})
                r.raise_for_status()
                txt = r.json()["message"]["content"]
                for x in json.loads(txt).get("ket_qua", []):
                    k = int(x["id"])
                    if 0 <= k < len(doan):
                        doan[k]["viet"] = str(x.get("viet", "")).strip()
                break
            except Exception as e:
                log(cb, f"  (thu lai lo {i}: {e})")
        log(cb, f"  Da dich {min(i + lo, len(doan))}/{len(doan)} cau")


def dich_opus(doan: list[dict], cb=None) -> None:
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    ten = "Helsinki-NLP/opus-mt-zh-vi"
    log(cb, "Dich bang opus-mt-zh-vi (du phong, chat luong vua phai)...")
    tok = AutoTokenizer.from_pretrained(ten)
    m = AutoModelForSeq2SeqLM.from_pretrained(ten).eval()
    can = [i for i, d in enumerate(doan) if not d["viet"]]
    for k in range(0, len(can), 16):
        ids = can[k:k + 16]
        with torch.no_grad():
            v = tok([doan[i]["goc"] for i in ids], return_tensors="pt", padding=True, truncation=True)
            ra = m.generate(**v, max_new_tokens=160, num_beams=4)
        for i, t in zip(ids, tok.batch_decode(ra, skip_special_tokens=True)):
            doan[i]["viet"] = t.strip()
    del m
    don_vram()


def bat_ollama():
    import os, time
    exe = shutil.which("ollama") or os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
    if exe and Path(exe).exists():
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(6)


def dich(doan, model_ollama: str, phong_cach: str, cb=None):
    if model_ollama and not ollama_co(model_ollama):
        bat_ollama()
    if model_ollama and ollama_co(model_ollama):
        log(cb, f"Dich bang Ollama ({model_ollama})...")
        dich_ollama(doan, model_ollama, phong_cach, cb)
    else:
        log(cb, "Khong thay Ollama/model -> dung bo dich du phong.")
    if any(not d["viet"] for d in doan):
        dich_opus(doan, cb)
    return doan

# ------------------------------------------------------------------ 4. phu de

def gio_srt(s: float) -> str:
    ms = int(round(max(s, 0) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s2, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s2:02d},{ms:03d}"


def ngat_dong(s: str, toi_da: int) -> str:
    tu, dong, hien = s.split(), [], ""
    for t in tu:
        if hien and len(hien) + 1 + len(t) > toi_da:
            dong.append(hien)
            hien = t
        else:
            hien = f"{hien} {t}".strip()
    if hien:
        dong.append(hien)
    if len(dong) > 2:  # toi da 2 dong: chia doi can bang
        giua = len(tu) // 2
        dong = [" ".join(tu[:giua]), " ".join(tu[giua:])]
    return "\n".join(dong)


def ghi_srt(doan, p: Path, cot: str, toi_da: int, song_ngu=False):
    out = []
    for i, d in enumerate(doan, 1):
        t = ngat_dong(d[cot], toi_da)
        if song_ngu and d.get("goc"):
            t += "\n" + d["goc"]
        out.append(f"{i}\n{gio_srt(d['bd'])} --> {gio_srt(d['kt'])}\n{t}\n")
    p.write_text("\n".join(out), encoding="utf-8")

# ------------------------------------------------------------------ 5. tach loi

def tach_loi(wav: Path, tm: Path, cb=None) -> Path | None:
    log(cb, "Tach loi goc / nhac nen bang Demucs...")
    try:
        chay([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs", "-o", str(tm), str(wav)])
        nen = tm / "htdemucs" / wav.stem / "no_vocals.wav"
        don_vram()
        return nen if nen.exists() else None
    except Exception as e:
        log(cb, f"  (Demucs loi, chuyen sang giam nho tieng goc: {str(e)[:200]})")
        return None

# ------------------------------------------------------------------ 6. thuyet minh

def co_gian(a: np.ndarray, sr: int, he_so: float, tm: Path) -> np.ndarray:
    """Tang toc giu cao do bang ffmpeg atempo."""
    if he_so <= 1.01:
        return a
    vao, ra = tm / "_cg_in.wav", tm / "_cg_out.wav"
    ghi_wav(vao, a, sr)
    chay([ffmpeg(), "-y", "-i", str(vao), "-filter:a", f"atempo={he_so:.3f}", str(ra)])
    b, _ = doc_wav(ra)
    return b.mean(axis=1)


def thuyet_minh(doan, giong: Path, tong_giay: float, toc_toi_da: float, tm: Path, cb=None) -> np.ndarray:
    from chuan_hoa import chuan_hoa, nap_tu_dien
    from doc_dai import BoDoc
    tu_dien = nap_tu_dien(VOICE / "tu_dien.txt")
    bd = BoDoc(kiem_tra=False)
    bd.dung_giong(giong, tm)
    sr = bd.sr
    van = [chuan_hoa(d["viet"], tu_dien) for d in doan]
    log(cb, f"Doc thuyet minh {len(van)} cau...")
    am = bd.sinh_lo(van)
    rong = np.zeros(int((tong_giay + 30) * sr), dtype=np.float32)
    cuoi_truoc = 0.0
    for i, (d, a) in enumerate(zip(doan, am)):
        if a.size == 0:
            continue
        ke = doan[i + 1]["bd"] if i + 1 < len(doan) else tong_giay
        cho = max(ke - d["bd"], 0.3)
        dai = len(a) / sr
        if dai > cho:  # dai hon cho trong -> tang toc nhe (giu cao do)
            a = co_gian(a, sr, min(dai / cho, toc_toi_da), tm)
        bat_dau = max(d["bd"], cuoi_truoc + 0.05)
        vt = int(bat_dau * sr)
        if vt + len(a) > len(rong):
            rong = np.concatenate([rong, np.zeros(vt + len(a) - len(rong), dtype=np.float32)])
        rong[vt:vt + len(a)] += a
        cuoi_truoc = bat_dau + len(a) / sr
        if (i + 1) % 10 == 0:
            log(cb, f"  {i + 1}/{len(doan)} cau")
    del bd
    don_vram()
    if sr != SR_RA:
        import torch
        import torchaudio.functional as F
        rong = F.resample(torch.from_numpy(rong), sr, SR_RA).numpy()
    return rong[: int((max(tong_giay, cuoi_truoc) + 0.5) * SR_RA)]

# ------------------------------------------------------------------ 7. tron + xuat

def tron(giong: np.ndarray | None, nen: np.ndarray, muc_nen_db: float) -> np.ndarray:
    """nen: (n,2) stereo 48k. giong: mono 48k. Tu dong ha nen khi co loi thuyet minh."""
    n = max(len(nen), len(giong) if giong is not None else 0)
    out = np.zeros((n, 2), dtype=np.float32)
    out[: len(nen)] = nen * (10 ** (muc_nen_db / 20))
    if giong is not None:
        # ducking: ha nen them 6dB o doan co thuyet minh
        k = int(SR_RA * 0.05)
        env = np.convolve((np.abs(giong) > 0.02).astype(np.float32), np.ones(k) / k, mode="same")
        env = np.clip(env * 4, 0, 1)
        duck = 1 - 0.5 * np.pad(env, (0, n - len(env)))[:n]
        out[: len(nen)] *= duck[: len(nen), None]
        g = giong / (np.max(np.abs(giong)) + 1e-9) * 0.85
        out[: len(g)] += g[:, None]
    dinh = np.max(np.abs(out)) or 1.0
    if dinh > 0.98:
        out = np.tanh(out / 0.98) * 0.98
    return out


def xuat_video(video: Path, am: Path, srt: Path | None, ra: Path, info: dict, cb=None):
    doc = info["h"] > info["w"]
    vf = []
    if srt is not None:
        co = 10 if doc else 17
        le = 60 if doc else 25
        style = (f"FontName=Arial,FontSize={co},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
                 f"BorderStyle=1,Outline=1.6,Shadow=0.6,Bold=1,MarginV={le}")
        vf = ["-vf", f"subtitles={srt.name}:force_style='{style}'"]
    co_so = [ffmpeg(), "-y", "-i", str(video), "-i", str(am), "-map", "0:v:0", "-map", "1:a:0"]
    duoi = ["-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(ra)]
    if not vf:
        chay(co_so + ["-c:v", "copy"] + duoi)
        return
    log(cb, "Gan phu de + xuat video (NVENC)...")
    try:
        chay(co_so + vf + ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21"] + duoi, cwd=srt.parent)
    except RuntimeError:
        log(cb, "  NVENC khong dung duoc -> dung libx264 (cham hon)")
        chay(co_so + vf + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"] + duoi, cwd=srt.parent)
