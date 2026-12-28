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
import time
from pathlib import Path

import numpy as np

GOC = Path(__file__).resolve().parent
VOICE = GOC.parent / "VoiceAI-Local"
sys.path.insert(0, str(VOICE))

SR_ASR = 16000
SR_RA = 48000
KY_TU_GIAY = 15.0  # toc do doc tieng Viet thoai mai ~15 ky tu/giay


NHAT_KY = GOC / "nhat_ky.log"


def log(cb, s):
    print(s)
    try:
        from datetime import datetime
        with open(NHAT_KY, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {s}\n")
    except Exception:
        pass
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
        raise RuntimeError(f"Loi lenh: {' '.join(cmd[:3])}...\n{r.stderr[-3000:]}")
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
              "stream=width,height,codec_name,r_frame_rate:format=duration", "-of", "json", str(video)])
    j = json.loads(r.stdout)
    st = (j.get("streams") or [{}])[0]
    try:
        a, b = str(st.get("r_frame_rate", "30/1")).split("/")
        fps = float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    return {"w": st.get("width", 1920), "h": st.get("height", 1080), "codec": st.get("codec_name", ""),
            "fps": fps if 5 <= fps <= 120 else 30.0,
            "dai": float(j.get("format", {}).get("duration", 0) or 0)}

# ------------------------------------------------------------------ 2. nhan dang

def nhan_dang_funasr(wav16: Path, cb=None, gioi_han_giay: int = 1800, im_lang_giay: int = 300) -> list[dict]:
    """Paraformer-zh chay trong tien trinh rieng. Chi dung khi model da tai xong (6_TaiModelTiengTrung.bat)."""
    import time
    if not (GOC / ".funasr_ok").exists():
        raise RuntimeError("chưa tải model Paraformer — chạy 6_TaiModelTiengTrung.bat một lần (tải nền, không giới hạn thời gian)")
    ra = wav16.with_name("funasr.json")
    p = subprocess.Popen([sys.executable, "-u", str(GOC / "funasr_chay.py"), str(wav16), str(ra)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    import threading
    dong_cuoi = []
    moc = {"t": time.time()}

    def doc():
        for d in p.stdout:
            d = d.rstrip()
            if not d:
                continue
            dong_cuoi.append(d)
            moc["t"] = time.time()
            if "%|" in d or "\x1b" in d or "it/s" in d or "B/s" in d or d.startswith(("WARNING", "rtf_avg")):
                continue  # bo thanh tien trinh lap lai
            if len(d) < 200:
                log(cb, "  " + d)
    threading.Thread(target=doc, daemon=True).start()
    t0 = time.time()
    while p.poll() is None:
        if time.time() - t0 > gioi_han_giay or time.time() - moc["t"] > im_lang_giay:
            p.kill()
            raise RuntimeError("Paraformer chạy quá lâu hoặc không phản hồi")
        time.sleep(1)
    if p.returncode != 0 or not ra.exists():
        raise RuntimeError("Paraformer lỗi: " + " | ".join(dong_cuoi[-3:])[:300])
    doan = json.loads(ra.read_text(encoding="utf-8"))
    don_vram()
    if not doan:
        raise RuntimeError("Paraformer không trả về câu nào")
    return gop_doan(doan)


TEN_NN = {"zh": "Trung", "ja": "Nhật", "ko": "Hàn", "en": "Anh", "yue": "Quảng Đông", "th": "Thái", "vi": "Việt"}


def nhan_dang(wav16: Path, ngon_ngu: str, cb=None, phu=None) -> list[dict]:
    """ngon_ngu: ngon ngu chinh. phu: danh sach ngon ngu phu co trong video (rong = chi 1 thu tieng)."""
    chinh = ngon_ngu.rstrip("+")
    phu = [x for x in (phu or []) if x and x != chinh]
    if ngon_ngu.endswith("+") and not phu:  # tuong thich lua chon cu
        phu = ["ja", "ko", "en"]
    hon_hop = bool(phu)
    doan = None
    if chinh == "zh":
        try:
            doan = nhan_dang_funasr(wav16, cb)
        except Exception as e:
            log(cb, f"  (Paraformer: {str(e)[:200]} -> dùng Whisper)")
    if doan is None:
        doan = nhan_dang_whisper(wav16, chinh, cb)
    if hon_hop:
        doan = sua_da_ngon_ngu(wav16, doan, chinh, cb, cho_phep=set(phu))
    return doan


def _vung_co_tieng(a: np.ndarray, bd: float, kt: float, nguong: float) -> float:
    """Ty le khung 30ms co tieng trong [bd, kt]."""
    x = a[int(bd * SR_ASR):int(kt * SR_ASR)]
    k = int(SR_ASR * 0.03)
    n = len(x) // k
    if n == 0:
        return 0.0
    e = np.sqrt(np.mean(x[: n * k].reshape(n, k) ** 2, axis=1))
    return float(np.mean(e > nguong))


def sua_da_ngon_ngu(wav16: Path, doan: list[dict], chinh: str, cb=None, cho_phep: set | None = None) -> list[dict]:
    """Video lan nhieu thu tieng: kiem tra ngon ngu tung cau bang Whisper, nghe lai cau khong phai ngon ngu chinh,
    va do cac khoang co tieng noi bi bo sot."""
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    phu_ten = ", ".join(TEN_NN.get(x, x) for x in sorted(cho_phep or [])) or "mọi thứ tiếng"
    log(cb, f"Kiểm tra câu nào là tiếng {phu_ten}...")
    hop_le = lambda nn: bool(nn) and nn != chinh and (not cho_phep or nn in cho_phep)
    gpu = torch.cuda.is_available()
    ten = "openai/whisper-large-v3-turbo"
    kieu = torch.float16 if gpu else torch.float32
    proc = WhisperProcessor.from_pretrained(ten)
    m = WhisperForConditionalGeneration.from_pretrained(ten, torch_dtype=kieu).to("cuda" if gpu else "cpu").eval()
    a, _ = doc_wav(wav16)
    a = a.mean(axis=1)

    tok = proc.tokenizer
    sot = tok.convert_tokens_to_ids("<|startoftranscript|>")
    ung_vien = sorted({chinh} | set(cho_phep or {"ja", "ko", "en", "zh"}))
    ma_nn = {nn: tok.convert_tokens_to_ids(f"<|{nn}|>") for nn in ung_vien}
    ma_nn = {nn: i for nn, i in ma_nn.items() if isinstance(i, int) and i != tok.unk_token_id}

    def doan_ngon_ngu(f):
        """Chi so sanh giua cac ngon ngu da khai bao -> chinh xac hon de Whisper tu doan."""
        with torch.no_grad():
            lg = m(input_features=f, decoder_input_ids=torch.tensor([[sot]], device=m.device)).logits[0, -1]
        diem = {nn: float(lg[i]) for nn, i in ma_nn.items()}
        tot = max(diem, key=diem.get)
        p = torch.softmax(torch.tensor(list(diem.values())), 0).max().item()
        return tot, p

    def nghe(bd, kt):
        clip = a[int(bd * SR_ASR):int(min(kt, bd + 29.5) * SR_ASR)]
        if len(clip) < SR_ASR * 0.3:
            return None, ""
        f = proc(clip, sampling_rate=SR_ASR, return_tensors="pt").input_features.to(m.device, kieu)
        nn, p = doan_ngon_ngu(f)
        if nn != chinh and p < 0.6:  # khong chac -> giu ngon ngu chinh
            nn = chinh
        if nn == chinh:
            return nn, ""
        with torch.no_grad():
            ra = m.generate(f, language=nn, task="transcribe", max_new_tokens=200)
        return nn, proc.batch_decode(ra, skip_special_tokens=True)[0].strip()

    doi = 0
    for d in doan:
        nn, txt = nghe(d["bd"], d["kt"])
        if hop_le(nn) and txt:
            d["goc"] = f"[{TEN_NN.get(nn, nn)}] {txt}"
            d["ngon_ngu"] = nn
            doi += 1
    # khoang trong co tieng noi ma lan dau bo sot
    nguong = float(np.percentile(np.abs(a), 99)) * 0.08
    moc = [0.0] + [x for d in doan for x in (d["bd"], d["kt"])] + [len(a) / SR_ASR]
    them = []
    for i in range(0, len(moc) - 1, 2):
        bd, kt = moc[i] + 0.1, moc[i + 1] - 0.1
        t = bd
        while kt - t >= 1.0:
            cuoi = min(kt, t + 28)
            if _vung_co_tieng(a, t, cuoi, nguong) > 0.15:
                # thu hep ve dung doan co tieng
                k = int(SR_ASR * 0.03)
                x = a[int(t * SR_ASR):int(cuoi * SR_ASR)]
                n = len(x) // k
                e = np.sqrt(np.mean(x[: n * k].reshape(n, k) ** 2, axis=1)) if n else np.zeros(0)
                co = np.where(e > nguong)[0]
                if co.size:
                    vb, vk = t + max(co[0] * 0.03 - 0.1, 0), t + min((co[-1] + 1) * 0.03 + 0.15, cuoi - t)
                    nn, txt = nghe(vb, vk)
                    if nn == chinh and vk - vb >= 0.4:
                        f2 = proc(a[int(vb * SR_ASR):int(vk * SR_ASR)], sampling_rate=SR_ASR,
                                  return_tensors="pt").input_features.to(m.device, kieu)
                        with torch.no_grad():
                            txt = proc.batch_decode(m.generate(f2, language=chinh, task="transcribe",
                                                               max_new_tokens=200), skip_special_tokens=True)[0].strip()
                    if txt and len(txt) > 1 and vk - vb >= 0.4 and (nn == chinh or hop_le(nn)):
                        nhan = f"[{TEN_NN.get(nn, nn)}] " if hop_le(nn) else ""
                        them.append({"bd": round(float(vb), 2), "kt": round(float(vk), 2), "goc": nhan + txt, "viet": "",
                                     "ngon_ngu": nn or chinh})
            t = cuoi
    del m
    don_vram()
    log(cb, f"  {doi} câu là tiếng khác, thêm {len(them)} đoạn bị bỏ sót.")
    return sorted(doan + them, key=lambda d: d["bd"])


def nhan_dang_whisper(wav16: Path, ngon_ngu: str, cb=None) -> list[dict]:
    log(cb, "Nhận dạng bằng Whisper...")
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
        if kq and d.get("nguoi") == kq[-1].get("nguoi") and (d["bd"] - kq[-1]["kt"]) < 0.3 and (kq[-1]["kt"] - kq[-1]["bd"]) < toi_thieu \
                and (d["kt"] - kq[-1]["bd"]) <= toi_da:
            kq[-1]["kt"] = d["kt"]
            kq[-1]["goc"] += (" " if re.search(r"[A-Za-z]$", kq[-1]["goc"]) else "") + d["goc"]
        else:
            kq.append(dict(d))
    return kq

# ------------------------------------------------------------------ 2b. doc phu de cung (OCR)

def _ocr_engine(cb=None):
    """RapidOCR: khong phong to anh (mac dinh no phong canh ngan len 736px -> rat cham voi dai phu de),
    chay bang card do hoa neu co onnxruntime-gpu."""
    gpu = False
    try:
        import torch  # nap DLL CUDA/cuDNN cua torch de onnxruntime-gpu dung chung
        import onnxruntime as ort
        gpu = torch.cuda.is_available() and "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        pass
    kw = dict(det_use_cuda=gpu, cls_use_cuda=gpu, rec_use_cuda=gpu,
              det_limit_side_len=960, det_limit_type="max", use_angle_cls=False)
    try:
        from rapidocr_onnxruntime import RapidOCR
        try:
            eng = RapidOCR(**kw)
        except KeyError:  # ban cu doi them duong dan model
            eng = RapidOCR(**kw, det_model_path="", cls_model_path="", rec_model_path="")
        except TypeError:
            eng = RapidOCR()
        log(cb, f"  RapidOCR chạy bằng {'card đồ họa (CUDA)' if gpu else 'CPU'}")

        def doc(p):
            try:
                kq, _ = eng(str(p), use_cls=False)
            except TypeError:
                kq, _ = eng(str(p))
            return [(b, t, float(sc)) for b, t, sc in (kq or [])]
        return doc
    except ImportError:
        from rapidocr import RapidOCR
        eng = RapidOCR()

        def doc(p):
            o = eng(str(p))
            if o is None or getattr(o, "boxes", None) is None:
                return []
            return [(b, t, float(sc)) for b, t, sc in zip(o.boxes, o.txts, o.scores)]
        return doc


def _hop_ngon_ngu(t: str, nn: str) -> bool:
    if nn in ("zh", "ja"):
        return bool(re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", t))
    if nn == "ko":
        return bool(re.search(r"[\uac00-\ud7af]", t))
    return bool(re.search(r"[A-Za-z]{2,}", t))


def doc_phu_de(video: Path, tm: Path, nn: str = "zh", tren: float = 0.62, duoi: float = 0.98,
               fps: int = 3, cb=None) -> list[dict]:
    """Doc phu de in san tren hinh. Moi cau giu o chu rieng (de che dung cho), loai chu la ngoai vi tri phu de."""
    from collections import Counter
    from difflib import SequenceMatcher
    import cv2
    import time as _t
    info = thong_tin_video(video)
    W, H = info["w"], info["h"]
    y0 = int(H * tren) // 2 * 2
    hb = max(2, int(H * (duoi - tren)) // 2 * 2)
    rong = min(W, 720)
    he_so = rong / W
    tm_k = tm / "khung_sub"
    if tm_k.exists():
        shutil.rmtree(tm_k)
    tm_k.mkdir()
    log(cb, f"Cắt vùng phụ đề ({int(tren * 100)}%–{int(duoi * 100)}% chiều cao), {fps} khung/giây...")
    chay([ffmpeg(), "-y", "-i", str(video), "-vf", f"fps={fps},crop={W}:{hb}:0:{y0},scale={rong}:-2",
          "-q:v", "3", str(tm_k / "%06d.jpg")])
    ds = sorted(tm_k.glob("*.jpg"))
    log(cb, f"Đọc chữ {len(ds)} khung hình (RapidOCR)...")
    doc = _ocr_engine(cb)

    # 1) OCR: moi khung -> danh sach dong chu (x0, y0, x1, y1 theo toa do video goc, chu)
    tho = []
    truoc_img, truoc, bo_qua, t_bd = None, [], 0, _t.time()
    for i, p in enumerate(ds):
        nho = cv2.resize(cv2.imread(str(p), cv2.IMREAD_GRAYSCALE), (160, 40))
        if truoc_img is not None and float(np.mean(cv2.absdiff(nho, truoc_img))) < 3.0:
            tho.append(truoc)
            bo_qua += 1
            continue
        truoc_img = nho
        dong = []
        for bx, t, sc in doc(p):
            t = t.strip()
            if sc < 0.6 or not t or not _hop_ngon_ngu(t, nn):
                continue
            xs = [pt[0] for pt in bx]
            ys = [pt[1] for pt in bx]
            dong.append((min(xs) / he_so, y0 + min(ys) / he_so, max(xs) / he_so, y0 + max(ys) / he_so, t))
        tho.append(dong)
        truoc = dong
        if (i + 1) % 100 == 0:
            da = _t.time() - t_bd
            log(cb, f"  {i + 1}/{len(ds)} khung (bỏ qua {bo_qua} khung không đổi, còn ~{da / (i + 1) * (len(ds) - i - 1) / 60:.0f} phút)")
    shutil.rmtree(tm_k, ignore_errors=True)

    # 2) Loai chu dung yen (tieu de, logo, hinh mo): xuat hien qua lau thi khong phai phu de
    nguong = max(0.4 * len(tho), 8 * fps)
    dem = Counter(d[4] for f in tho for d in {x[4]: x for x in f}.values())
    vi_tri = lambda d: (round(d[0] / 24), round(d[1] / 24), round(d[2] / 24), round(d[3] / 24))
    dem_vt = Counter(k for f in tho for k in {vi_tri(x) for x in f})
    tinh = {t for t, c in dem.items() if c >= nguong}
    tinh_vt = {k for k, c in dem_vt.items() if c >= nguong}
    if tinh or tinh_vt:
        log(cb, f"  Bỏ qua {len(tinh_vt) or len(tinh)} dòng chữ đứng yên (tiêu đề/logo/hình mờ)")
    tho = [[d for d in f if d[4] not in tinh and vi_tri(d) not in tinh_vt] for f in tho]
    # Xac dinh dong phu de that: chieu cao dong (trung vi) + vi tri day hay gap nhat (uu tien chu can giua)
    tat_ca = [d for f in tho for d in f]
    if not tat_ca:
        log(cb, "Không thấy chữ nào trong vùng phụ đề.")
        return []
    giua = [d for d in tat_ca if abs((d[0] + d[2]) / 2 - W / 2) < W * 0.18]
    mau = giua if len(giua) >= 0.3 * len(tat_ca) else tat_ca
    cao = float(np.median([d[3] - d[1] for d in mau]))
    bin_ = max(4.0, cao / 2)
    day_mode = Counter(round(d[3] / bin_) for d in mau).most_common(1)[0][0] * bin_
    hop_le = lambda d: (d[3] - d[1]) < cao * 1.8 and day_mode - cao * 2.6 <= d[3] <= day_mode + cao * 0.9

    khung = []  # (t, chu, hop)
    for i, f in enumerate(tho):
        dong = sorted([d for d in f if hop_le(d)], key=lambda d: (round(d[1] / max(cao, 1)), d[0]))
        noi = "" if nn in ("zh", "ja") else " "
        chu = noi.join(d[4] for d in dong)
        hop = (min(d[0] for d in dong), min(d[1] for d in dong), max(d[2] for d in dong), max(d[3] for d in dong)) if dong else None
        khung.append((i / fps, chu, hop))

    # 3) Gop khung lien tiep giong nhau thanh cau, moi cau giu o chu (trung vi cac khung)
    giong = lambda a, b: SequenceMatcher(None, a, b).ratio() >= 0.7
    doan, cur = [], None
    for t, chu, hop in khung:
        if chu and cur and giong(chu, cur["mau"]):
            cur["kt"] = t + 1 / fps
            cur["bien"][chu] += 1
            cur["hop"].append(hop)
        else:
            if cur:
                doan.append(cur)
            cur = {"bd": t, "kt": t + 1 / fps, "mau": chu, "bien": Counter({chu: 1}), "hop": [hop]} if chu else None
    if cur:
        doan.append(cur)
    kq, cau_hop = [], []
    for d in doan:
        if d["kt"] - d["bd"] < 0.3:
            continue
        chu = d["bien"].most_common(1)[0][0]
        hs = np.array([h for h in d["hop"] if h])
        hop = [float(np.median(hs[:, k])) for k in range(4)]
        if kq and kq[-1]["goc"] == chu and d["bd"] - kq[-1]["kt"] < 0.5:
            kq[-1]["kt"] = round(d["kt"], 2)
            cau_hop[-1]["kt"] = kq[-1]["kt"]
            continue
        kq.append({"bd": round(d["bd"], 2), "kt": round(d["kt"], 2), "goc": chu, "viet": ""})
        cau_hop.append({"bd": kq[-1]["bd"], "kt": kq[-1]["kt"], "x0": hop[0], "y0": hop[1], "x1": hop[2], "y1": hop[3],
                        "goc": chu})

    # 4) Luu vung: o chu tung cau + vung chung (vi tri hay gap) de du phong
    if cau_hop:
        med = lambda k: float(np.median([c[k] for c in cau_hop]))
        vung = {"W": W, "H": H, "cao_dong": round(cao, 1), "fps": fps, "cau": cau_hop}
        x0, x1 = max(0, med("x0") - cao * 0.4), min(W, med("x1") + cao * 0.4)
        yy1 = min(H, day_mode + cao * 0.3)
        yy0 = max(0, yy1 - cao * 1.6)
        vung.update({"x": int(x0) // 2 * 2, "y": int(yy0) // 2 * 2, "w": int(x1 - x0) // 2 * 2, "h": int(yy1 - yy0) // 2 * 2})
        (tm / "vung_sub.json").write_text(json.dumps(vung), encoding="utf-8")
    log(cb, f"Đọc được {len(kq)} câu phụ đề (dòng chữ cao ~{cao:.0f}px; {bo_qua}/{len(ds)} khung không đổi được bỏ qua).")
    return kq


def ghep_ocr_va_nghe(ocr: list[dict], nghe: list[dict], cb=None) -> list[dict]:
    """Video co phu de cung o phan lon nhung vai doan khong co: giu cau doc tu phu de,
    them cau nghe duoc nam trong khoang trong (trung phu de < 30% thoi luong cau)."""
    them = []
    for v in nghe:
        dai = max(v["kt"] - v["bd"], 0.01)
        trung = sum(max(0.0, min(v["kt"], c["kt"]) - max(v["bd"], c["bd"])) for c in ocr)
        if trung / dai < 0.3:
            them.append(dict(v, nguon="nghe"))
    kq = sorted([dict(c, nguon="phu_de") for c in ocr] + them, key=lambda d: d["bd"])
    for a, b in zip(kq, kq[1:]):  # khong chong nhau
        if a["kt"] > b["bd"]:
            a["kt"] = max(a["bd"] + 0.3, b["bd"])
    log(cb, f"Kết hợp: {len(ocr)} câu từ phụ đề + {len(them)} câu nghe được ở đoạn không có phụ đề.")
    return kq


def can_theo_phu_de(doan: list[dict], cau: list[dict], cb=None) -> list[dict]:
    """Dua moc thoi gian cau Viet ve dung moc phu de Trung tren hinh: cau Viet doi khi phu de Trung doi.
    - Moi cau Viet gan vao cau Trung trung gio nhieu nhat (hoac gan nhat trong 0,5 giay).
    - Cau Viet trai qua nhieu cau Trung -> gop cac cau Trung do thanh 1 khoang (khong de khung trong).
    - Cau Viet khong co phu de Trung nao gan (loi noi khong co sub) -> giu nguyen gio."""
    if not cau:
        return doan
    cau = sorted(cau, key=lambda c: c["bd"])
    n = len(cau)
    cha = list(range(n))

    def goc_(i):
        while cha[i] != i:
            cha[i] = cha[cha[i]]
            i = cha[i]
        return i

    def gop(i, j):
        cha[goc_(i)] = goc_(j)

    gan, le = {}, []
    for v in doan:
        ov = [max(0.0, min(v["kt"], c["kt"]) - max(v["bd"], c["bd"])) for c in cau]
        tot = max(range(n), key=lambda i: ov[i])
        if ov[tot] <= 0:
            kc = [min(abs(v["bd"] - c["kt"]), abs(c["bd"] - v["kt"])) for c in cau]
            tot = min(range(n), key=lambda i: kc[i])
            if kc[tot] > 0.25:
                le.append(dict(v))
                continue
        gan.setdefault(tot, []).append(v)
        # cau Viet phu len cau Trung khac dang ke -> gop
        for i, o in enumerate(ov):
            if i != tot and o >= min(0.4, 0.3 * (cau[i]["kt"] - cau[i]["bd"])):
                gop(i, tot)
    nhom = {}
    for i in range(n):
        nhom.setdefault(goc_(i), []).append(i)
    kq, trong = [], 0
    for ids in nhom.values():
        vs = []
        for i in sorted(ids):
            for v in gan.get(i, []):
                if v not in vs:
                    vs.append(v)
        if not vs:
            trong += len(ids)
            continue
        vs.sort(key=lambda v: v["bd"])
        kq.append({"bd": min(cau[i]["bd"] for i in ids), "kt": max(cau[i]["kt"] for i in ids),
                   "goc": " ".join(v.get("goc", "") for v in vs).strip(),
                   "viet": " ".join(t if t.endswith(_DAU_NGAT) or k == len(vs) - 1 else t + ","
                                    for k, t in enumerate(v["viet"].strip() for v in vs))})
    kq += le
    kq.sort(key=lambda d: d["bd"])
    for a, b in zip(kq, kq[1:]):  # khong chong nhau
        if a["kt"] > b["bd"]:
            a["kt"] = b["bd"]
    log(cb, f"Căn theo phụ đề Trung: {len(doan)} câu Việt -> {len(kq)} câu đúng mốc phụ đề"
            + (f"; {trong} câu Trung chưa có bản dịch (nên dùng chế độ phụ đề cứng ở Bước 1)" if trong else ""))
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


def _goi_ollama(model: str, he_thong: str, noi_dung: str, nhiet=0.3) -> dict:
    import requests
    r = requests.post("http://127.0.0.1:11434/api/chat", timeout=600, json={
        "model": model, "stream": False, "format": "json", "think": False,
        "options": {"temperature": nhiet, "num_ctx": 8192},
        "messages": [{"role": "system", "content": he_thong}, {"role": "user", "content": noi_dung}]})
    r.raise_for_status()
    txt = r.json()["message"]["content"]
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
    m = re.search(r"\{.*\}", txt, flags=re.S)
    return json.loads(m.group(0) if m else txt)


KHOA_CLAUDE = GOC / "khoa_claude.txt"
KHOA_DEEPL = GOC / "khoa_deepl.txt"


def khoa_deepl() -> str:
    import os
    k = os.environ.get("DEEPL_AUTH_KEY", "").strip()
    if not k and KHOA_DEEPL.exists():
        k = KHOA_DEEPL.read_text(encoding="utf-8").strip()
    return k


_NHAN_DEEPL = {"Nhật": "JA", "Hàn": "KO", "Anh": "EN", "Thái": "TH", "Quảng Đông": "ZH", "Trung": "ZH"}


def dich_deepl(doan: list[dict], ngu_canh: dict, cb=None, lo: int = 25) -> int:
    """Dich bang DeepL API (zh/ja/ko/en -> vi). ngu_canh (tom tat, nhan vat) gui qua tham so context:
    giup DeepL hieu cau ngan, va khong bi tinh vao so ky tu."""
    import requests
    k = khoa_deepl()
    if not k:
        raise RuntimeError("Chưa có khóa DeepL")
    url = ("https://api-free.deepl.com" if k.endswith(":fx") else "https://api.deepl.com") + "/v2/translate"
    nen = []
    if ngu_canh.get("tom_tat"):
        nen.append("Tóm tắt: " + str(ngu_canh["tom_tat"]))
    for nv in ngu_canh.get("nhan_vat") or []:
        if isinstance(nv, dict):
            nen.append(f"Nhân vật: {nv.get('ten', '')} - {nv.get('vai', '')}")
    if ngu_canh.get("nguoi_ke"):
        nen.append("Người kể: " + str(ngu_canh["nguoi_ke"]))
    # tach nhan [Nhat]/[Han]... de bao DeepL dung ngon ngu nguon; cau khong nhan la tieng Trung
    nhom: dict[str, list[tuple[int, str]]] = {}
    for i, d in enumerate(doan):
        if d.get("viet"):
            continue
        g = d["goc"].strip()
        m = re.match(r"^\[([^\]]+)\]\s*(.*)$", g, re.S)
        nn = _NHAN_DEEPL.get(m.group(1).strip(), "") if m else "ZH"
        nhom.setdefault(nn, []).append((i, m.group(2) if m and nn else g))
    xong = 0
    for nn, ds in nhom.items():
        for a in range(0, len(ds), lo):
            phan = ds[a:a + lo]
            lan_can = [doan[j]["goc"] for j in range(max(0, phan[0][0] - 3), min(len(doan), phan[-1][0] + 4))]
            body = {"text": [t for _, t in phan], "target_lang": "VI",
                    "context": "\n".join(nen + ["Lời thoại xung quanh:"] + lan_can)[:4000]}
            if nn:
                body["source_lang"] = nn
            r = None
            for _ in range(3):
                r = requests.post(url, json=body, timeout=60, headers={"Authorization": f"DeepL-Auth-Key {k}"})
                if r.status_code not in (429, 503):
                    break
                time.sleep(3)
            if r.status_code in (401, 403):
                raise RuntimeError("Khóa DeepL sai hoặc hết hạn (lỗi %d)" % r.status_code)
            if r.status_code == 456:
                raise RuntimeError("Đã dùng hết số ký tự DeepL của tháng")
            r.raise_for_status()
            for (i, _), t in zip(phan, r.json().get("translations", [])):
                v = (t.get("text") or "").strip()
                if v:
                    doan[i]["viet"] = v
                    xong += 1
            log(cb, f"  DeepL đã dịch {xong} câu")
    return xong


def khoa_claude() -> str:
    import os
    k = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not k and KHOA_CLAUDE.exists():
        k = KHOA_CLAUDE.read_text(encoding="utf-8").strip()
    return k


def _goi_claude(model: str, he_thong: str, noi_dung: str, nhiet=0.3) -> dict:
    import requests
    k = khoa_claude()
    if not k:
        raise RuntimeError("Chưa có khóa API Claude")
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=600, headers={
        "x-api-key": k, "anthropic-version": "2023-06-01", "content-type": "application/json"}, json={
        "model": model, "max_tokens": 8000, "temperature": nhiet,
        "system": he_thong + " Chỉ trả về đúng một đối tượng JSON, không thêm chữ nào khác.",
        "messages": [{"role": "user", "content": noi_dung}]})
    if r.status_code in (401, 403, 429) or (r.status_code == 400 and "credit" in r.text):
        raise LoiDangNhap(f"Claude API {r.status_code}: {r.text[:200]}")
    if r.status_code != 200:
        raise RuntimeError(f"Claude API {r.status_code}: {r.text[:200]}")
    txt = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", txt, flags=re.S)
    return json.loads(m.group(0) if m else txt)


class LoiDangNhap(RuntimeError):
    pass


TRANG_THAI = {"du_phong": None, "hong": None}  # model Ollama du phong; ly do Claude hong


def claude_code_exe() -> str | None:
    return shutil.which("claude")


def _goi_claude_code(model: str, he_thong: str, noi_dung: str, nhiet=0.3) -> dict:
    """Goi Claude Code (claude -p) da dang nhap bang goi Pro/Max: tinh vao han muc cua goi, khong can khoa API."""
    exe = claude_code_exe()
    if not exe:
        raise RuntimeError("Chưa cài Claude Code (lệnh 'claude')")
    ten = model.split(":", 1)[1] if ":" in model else "sonnet"
    prompt = (he_thong + " Chỉ trả về đúng một đối tượng JSON, không thêm chữ nào khác, không dùng công cụ.\n\n"
              + noi_dung)
    import tempfile
    tm_ai = Path(tempfile.gettempdir()) / "studioviet_ai"  # khong chay trong thu muc du an -> khong lam rac lich su
    tm_ai.mkdir(exist_ok=True)
    lenh = [exe, "-p", "--output-format", "json", "--model", ten, "--max-turns", "1"]
    if TRANG_THAI.get("khong_luu_phien", True):
        lenh.append("--no-session-persistence")  # khong luu phien -> khong hien thanh tac vu trong cac app khac
    r = subprocess.run(lenh, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=900, cwd=str(tm_ai), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 and "no-session-persistence" in (r.stderr + r.stdout) and "unknown" in (r.stderr + r.stdout).lower():
        TRANG_THAI["khong_luu_phien"] = False  # ban Claude Code cu chua co co nay
        return _goi_claude_code(model, he_thong, noi_dung, nhiet)
    if r.returncode != 0 or '"is_error":true' in r.stdout.replace(" ", ""):
        thong_bao = (r.stderr or r.stdout)[-400:]
        if re.search(r"log ?in|auth|time limit|credential|expired|usage limit|rate limit", thong_bao, re.I):
            raise LoiDangNhap(thong_bao.strip())
        raise RuntimeError(f"Claude Code lỗi: {thong_bao}")
    try:
        txt = json.loads(r.stdout).get("result", "")
    except Exception:
        txt = r.stdout
    m = re.search(r"\{.*\}", txt, flags=re.S)
    return json.loads(m.group(0) if m else txt)


def _goi(model: str, he_thong: str, noi_dung: str, nhiet=0.3) -> dict:
    if model.startswith("claude") and TRANG_THAI["hong"]:
        if not TRANG_THAI["du_phong"]:
            raise RuntimeError("Claude không dùng được và không có Ollama dự phòng")
        return _goi_ollama(TRANG_THAI["du_phong"], he_thong, noi_dung, nhiet)
    try:
        if model.startswith("claudecode"):
            return _goi_claude_code(model, he_thong, noi_dung, nhiet)
        if model.startswith("claude"):
            return _goi_claude(model, he_thong, noi_dung, nhiet)
    except LoiDangNhap as e:
        TRANG_THAI["hong"] = str(e)
        if TRANG_THAI.get("cb"):
            log(TRANG_THAI["cb"], "⚠ Claude báo lỗi đăng nhập hoặc hết hạn mức: " + str(e)[:160])
            log(TRANG_THAI["cb"], "  -> Phần còn lại chạy bằng Ollama "
                + (TRANG_THAI["du_phong"] or "(không có)") + ". Đăng nhập lại: chạy 5_CaiClaudeCode.bat")
        return _goi(model, he_thong, noi_dung, nhiet)
    return _goi_ollama(model, he_thong, noi_dung, nhiet)


def _lay_ds_dich(j, so: int) -> dict[int, str]:
    """Chap nhan nhieu kieu JSON model co the tra ve."""
    ds = None
    if isinstance(j, dict):
        for k in ("ket_qua", "results", "translations", "data", "items", "can_dich"):
            if isinstance(j.get(k), list):
                ds = j[k]
                break
        if ds is None:
            ds = next((v for v in j.values() if isinstance(v, list)), None)
        if ds is None:  # dang {"0": "...", "1": "..."}
            ds = [{"id": k, "viet": v} for k, v in j.items() if isinstance(v, str)]
    elif isinstance(j, list):
        ds = j
    out = {}
    for vt, x in enumerate(ds or []):
        if isinstance(x, str):
            out[vt] = x
            continue
        if not isinstance(x, dict):
            continue
        v = x.get("viet") or x.get("vi") or x.get("dich") or x.get("translation") or x.get("text") or ""
        try:
            k = int(x.get("id", vt))
        except (TypeError, ValueError):
            k = vt
        out[k] = str(v)
    return out


def boi_canh(doan: list[dict], model: str, cb=None) -> dict:
    """Luot 1: doc ca kich ban, sua loi nghe nham, chot nhan vat + cach xung ho."""
    he_thong = ("Bạn là biên tập viên phim Trung Quốc (có thể lẫn câu tiếng Nhật, Hàn, Anh được gắn nhãn). Văn bản dưới đây do máy nghe chép lại nên có thể SAI CHỮ "
                "ĐỒNG ÂM (ví dụ 中日混血 bị nghe thành 终日混鞋). Hãy đọc toàn bộ, suy luận nội dung đúng. "
                'Trả về JSON: {"tom_tat": "2-3 câu tiếng Việt", "nhan_vat": [{"ten": "...", "vai": "...", '
                '"xung_ho": "cách xưng hô tiếng Việt phù hợp"}], "nguoi_ke": "ngôi kể và giới tính nếu đoán được", '
                '"sua_loi": [{"id": số dòng, "dung": "câu tiếng Trung đã sửa"}]}')
    noi_dung = "\n".join(f"{i}: {d['goc']}" for i, d in enumerate(doan))
    try:
        j = _goi(model, he_thong, noi_dung, 0.2)
        log(cb, f"  Bối cảnh: {str(j.get('tom_tat', ''))[:160]}")
        return j if isinstance(j, dict) else {}
    except Exception as e:
        log(cb, f"  (Bỏ qua bước bối cảnh: {e})")
        return {}


def dich_ollama(doan: list[dict], model: str, phong_cach: str, cb=None) -> None:
    bc = boi_canh(doan, model, cb)
    sua = {}
    for x in bc.get("sua_loi", []) if isinstance(bc.get("sua_loi"), list) else []:
        try:
            sua[int(x["id"])] = str(x["dung"])
        except Exception:
            pass
    if sua:
        log(cb, f"  Sửa {len(sua)} câu nghe nhầm")
    for k, v in sua.items():
        if 0 <= k < len(doan) and v.strip():
            doan[k]["goc"] = v.strip()
    he_thong = ("Bạn là biên dịch viên thuyết minh video sang tiếng Việt chuyên nghiệp. Câu gốc chủ yếu tiếng Trung; câu có nhãn như [Nhật], [Hàn], [Anh] là tiếng đó, vẫn dịch sang tiếng Việt và bỏ nhãn. Dịch tự nhiên như người Việt nói, "
                "đúng ngữ cảnh, giữ xưng hô NHẤT QUÁN theo bối cảnh đã cho. Nếu câu gốc có chữ nghe nhầm, dịch theo nghĩa "
                f"đúng nhất. Phong cách: {phong_cach}. Mỗi câu không dài hơn 'toi_da' ký tự để đọc kịp. "
                'Trả về JSON đúng dạng {"ket_qua":[{"id": <số>, "viet": "<câu tiếng Việt>"}]} cho MỌI id được gửi.')
    ngu_canh = {k: bc.get(k) for k in ("tom_tat", "nhan_vat", "nguoi_ke") if bc.get(k)}

    def lo_dich(ids: list[int]) -> int:
        vao = [{"id": i, "nguoi": doan[i].get("nguoi"), "goc": doan[i]["goc"],
                "toi_da": max(8, int((doan[i]["kt"] - doan[i]["bd"]) * KY_TU_GIAY))} for i in ids]
        truoc = [doan[k]["viet"] or doan[k]["goc"] for k in range(max(0, ids[0] - 3), ids[0])]
        nd = json.dumps({"boi_canh": ngu_canh, "cau_truoc": truoc, "can_dich": vao}, ensure_ascii=False)
        kq = _lay_ds_dich(_goi(model, he_thong, nd), len(ids))
        n = 0
        for vt, i in enumerate(ids):  # theo id, neu model danh lai id tu 0 thi theo vi tri
            v = kq.get(i) or (kq.get(vt) if i not in kq else "")
            if v and v.strip():
                doan[i]["viet"] = v.strip()
                n += 1
        return n

    lo = 40 if model.startswith("claude") else 10  # Claude doc duoc nhieu -> it lan goi hon
    for a in range(0, len(doan), lo):
        ids = list(range(a, min(a + lo, len(doan))))
        try:
            lo_dich(ids)
        except Exception as e:
            log(cb, f"  (lô {a}: {str(e)[:120]})")
        thieu = [i for i in ids if not doan[i]["viet"]]
        for i in thieu:  # thu tung cau
            try:
                lo_dich([i])
            except Exception:
                pass
        log(cb, f"  Đã dịch {sum(1 for d in doan[:ids[-1] + 1] if d['viet'])}/{len(doan)} câu")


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
            doan[i]["_opus"] = True
    del m
    don_vram()


def bat_ollama():
    import os, time
    exe = shutil.which("ollama") or os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
    if exe and Path(exe).exists():
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(6)


HAN = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def kiem_tra_luat(d: dict) -> list[str]:
    """Kiem tra khong can AI: con chu Trung, rong, qua dai so voi thoi luong, mat so lieu."""
    loi, v = [], d.get("viet", "")
    if not v.strip():
        return ["Chưa dịch"]
    if HAN.search(v):
        loi.append("Còn chữ Trung/Nhật/Hàn")
    toi_da = max(8, (d["kt"] - d["bd"]) * KY_TU_GIAY)
    if len(v) > toi_da * 1.35:
        loi.append(f"Dài {len(v)}/{int(toi_da)} ký tự, sẽ phải đọc nhanh")
    so_goc = re.findall(r"\d+", d.get("goc", ""))
    if so_goc and not re.search(r"\d", v) and not re.search(r"(một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|trăm|nghìn|triệu)", v):
        loi.append("Có thể mất số liệu")
    return loi


def bien_tap(doan: list[dict], model: str, cb=None) -> None:
    """Luot 3: bien tap vien AI soat tung cau, tu sua loi va ghi chu cau con nghi ngo."""
    he_thong = ("Bạn là biên tập viên thuyết minh phim sang tiếng Việt khó tính (câu gốc có thể là tiếng Trung hoặc có nhãn [Nhật], [Hàn], [Anh]). Với MỖI câu: so bản dịch với câu gốc "
                "và ngữ cảnh trước/sau; sửa nếu sai nghĩa, sai xưng hô, sai tên riêng, câu cứng như máy dịch, "
                "hoặc dài hơn 'toi_da'. Giữ nguyên câu đã tốt. "
                'Trả về JSON {"ket_qua":[{"id":<số>,"viet":"<bản cuối>","sua":"<ngắn gọn đã sửa gì, rỗng nếu không sửa>",'
                '"nghi_ngo":"<điều còn chưa chắc cần người duyệt xem, rỗng nếu không>"}]} cho MỌI id.')
    lo = 40 if model.startswith("claude") else 8
    for a in range(0, len(doan), lo):
        ids = list(range(a, min(a + lo, len(doan))))
        vao = [{"id": i, "goc": doan[i]["goc"], "viet": doan[i]["viet"],
                "toi_da": max(8, int((doan[i]["kt"] - doan[i]["bd"]) * KY_TU_GIAY))} for i in ids]
        nd = json.dumps({"truoc": [doan[k]["viet"] for k in range(max(0, a - 2), a)],
                         "sau": [doan[k]["goc"] for k in range(ids[-1] + 1, min(len(doan), ids[-1] + 3))],
                         "can_soat": vao}, ensure_ascii=False)
        try:
            j = _goi(model, he_thong, nd, 0.2)
            ds = j.get("ket_qua") if isinstance(j, dict) else None
            for vt, x in enumerate(ds or []):
                if not isinstance(x, dict):
                    continue
                try:
                    i = int(x.get("id", ids[vt] if vt < len(ids) else -1))
                except (TypeError, ValueError):
                    continue
                if i not in ids and vt < len(ids):
                    i = ids[vt]
                if i not in ids:
                    continue
                moi = str(x.get("viet") or "").strip()
                if moi and moi != doan[i]["viet"] and not HAN.search(moi):
                    doan[i]["viet"] = moi
                    doan[i].setdefault("ghi_chu", []).append("Đã sửa: " + (str(x.get("sua") or "").strip() or "câu dịch"))
                ng = str(x.get("nghi_ngo") or "").strip()
                if ng:
                    doan[i].setdefault("ghi_chu", []).append("⚠ " + ng)
        except Exception as e:
            log(cb, f"  (bỏ qua soát lô {a}: {str(e)[:120]})")
        log(cb, f"  Đã soát {ids[-1] + 1}/{len(doan)} câu")


def dich(doan, model_ollama: str, phong_cach: str, cb=None, tu_bien_tap: bool = True, may_ai: str = "ollama"):
    model = None
    dung_deepl = may_ai.startswith("deepl")
    if dung_deepl:  # "deepl+<AI bien tap>": DeepL dich, AI lo boi canh + bien tap
        may_ai = may_ai.split("+", 1)[1] if "+" in may_ai else "ollama"
        if not khoa_deepl():
            log(cb, "Chưa có khóa DeepL -> dịch bằng AI như thường.")
            dung_deepl = False
    ung_vien = [m.strip() for m in model_ollama.split(",") if m.strip()] or ["qwen3:8b", "qwen3:4b"]
    TRANG_THAI.update(hong=None, cb=cb, du_phong=None)
    if may_ai.startswith("claude"):
        if not any(ollama_co(m) for m in ung_vien):
            bat_ollama()
        TRANG_THAI["du_phong"] = next((m for m in ung_vien if ollama_co(m)), None)
    if may_ai.startswith("claudecode"):
        if claude_code_exe():
            model = may_ai
        else:
            log(cb, "Chưa cài Claude Code -> dùng Ollama trên máy.")
    elif may_ai.startswith("claude"):
        if khoa_claude():
            model = may_ai
        else:
            log(cb, "Chưa có khóa API Claude -> dùng Ollama trên máy.")
    if model is None:
        if not any(ollama_co(m) for m in ung_vien):
            bat_ollama()
        model = next((m for m in ung_vien if ollama_co(m)), None)
    if dung_deepl:
        log(cb, "Dịch bằng DeepL" + (f" (AI {model} đọc bối cảnh và biên tập)" if model else "") + "...")
        bc = boi_canh(doan, model, cb) if model else {}
        for x in bc.get("sua_loi", []) if isinstance(bc.get("sua_loi"), list) else []:
            try:
                k_, v_ = int(x["id"]), str(x["dung"]).strip()
                if 0 <= k_ < len(doan) and v_:
                    doan[k_]["goc"] = v_
            except Exception:
                pass
        try:
            dich_deepl(doan, {k: bc.get(k) for k in ("tom_tat", "nhan_vat", "nguoi_ke") if bc.get(k)}, cb)
        except Exception as e:
            log(cb, f"  DeepL lỗi: {str(e)[:160]} -> dịch phần còn lại bằng AI.")
        if model and any(not d["viet"] for d in doan):
            dich_ollama([d for d in doan if not d["viet"]], model, phong_cach, cb)
        if model and not tu_bien_tap:
            log(cb, "  Gợi ý: bật 'Biên tập tự động' để AI chỉnh xưng hô và độ dài câu sau DeepL.")
    elif model:
        log(cb, f"Dịch bằng {'Claude' if model.startswith('claude') else 'Ollama'} ({model})...")
        if model.startswith("claudecode"):
            log(cb, "  (Claude Code tính vào hạn mức gói Pro; video dài có thể dùng nhiều lượt)")
        dich_ollama(doan, model, phong_cach, cb)
    else:
        log(cb, f"Không thấy Ollama hoặc model {ung_vien} -> dùng bộ dịch dự phòng.")
    thieu = sum(1 for d in doan if not d["viet"])
    if thieu:
        log(cb, f"Còn {thieu} câu chưa dịch -> bộ dịch dự phòng opus-mt (kém hơn, nên sửa tay).")
        dich_opus(doan, cb)
        for d in doan:
            if d.get("_opus"):
                d.setdefault("ghi_chu", []).append("⚠ Dịch dự phòng, nên xem lại")
    if model and tu_bien_tap:
        log(cb, f"Biên tập tự động ({model}): soát và sửa từng câu...")
        bien_tap(doan, model, cb)
    for d in doan:  # kiem tra luat cuoi cung
        for l in kiem_tra_luat(d):
            d.setdefault("ghi_chu", []).append("⚠ " + l)
    so_sua = sum(1 for d in doan if any(g.startswith("Đã sửa") for g in d.get("ghi_chu", [])))
    so_canh_bao = sum(1 for d in doan if any(g.startswith("⚠") for g in d.get("ghi_chu", [])))
    log(cb, f"Kết quả soát: tự sửa {so_sua} câu, {so_canh_bao} câu cần bạn xem (đánh dấu ⚠).")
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

def _ass_tg(t: float) -> str:
    t = max(t, 0)
    h, r = divmod(t, 3600)
    m, r = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{r:05.2f}"


def _boc_dong(chu: str, toi_da: int) -> list[str]:
    tu, dong, cur = chu.split(), [], ""
    for w in tu:
        if cur and len(cur) + 1 + len(w) > toi_da:
            dong.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        dong.append(cur)
    return dong


_PHONG = {}


def _do_rong(chu: str, fs: float) -> float:
    """Chieu rong (px) cua chuoi o co chu fs, do bang phong Arial Bold that (uoc luong neu khong co)."""
    if "f" not in _PHONG:
        _PHONG["f"] = None
        try:
            from PIL import ImageFont
            for ten in ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"):
                try:
                    _PHONG["f"] = ImageFont.truetype(ten, 100)
                    break
                except OSError:
                    continue
        except Exception:
            pass
    f = _PHONG["f"]
    if f is None:
        return len(chu) * fs * 0.56
    return f.getlength(chu) * fs / 100


def _chia_dong(chu: str, n: int) -> list[str]:
    """Chia cau thanh n dong co chieu rong gan bang nhau (theo phong that)."""
    tu = chu.split()
    if n <= 1 or len(tu) < n:
        return [chu]
    tong = _do_rong(chu, 100)
    dong, cur = [], []
    for w in tu:
        thu = " ".join(cur + [w])
        con_lai = n - len(dong)
        if cur and con_lai > 1 and _do_rong(thu, 100) > tong / n * 1.04:
            dong.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    dong.append(" ".join(cur))
    return dong


MAU_KHUNG = {"trang": ("&H00F4F4F4", "&H00141414"), "den": ("&H00141414", "&H00FFFFFF")}  # (khung, chu) dang BGR


_DAU_NGAT = (",", ".", ";", ":", "!", "?", "…", "—", "-")
_TU_NOI = {"là", "của", "và", "với", "thì", "mà", "những", "các", "một", "cái", "cho", "để", "ở", "trong",
           "đã", "đang", "sẽ", "không", "cũng", "rất", "người", "bị", "được", "nhưng", "hay", "hoặc", "nếu", "khi"}


def ngat_dong_thong_minh(chu: str, fs: float, rong_toi_da: float, toi_da_dong: int = 3) -> list[str] | None:
    """Ngat dong kieu phu de: 1 dong neu vua; nhieu dong thi uu tien sau dau cau, chia deu,
    tranh 1 chu le loi o dong cuoi/dau. Tra None neu khong vua voi so dong cho phep."""
    if _do_rong(chu, fs) <= rong_toi_da:
        return [chu]
    tu = chu.split()
    n = len(tu)
    rong = [_do_rong(" ".join(tu[i:j]), fs) for i in range(n + 1) for j in range(n + 1)]
    R = lambda i, j: rong[i * (n + 1) + j]
    tong = R(0, n)

    def phat(k):  # chi phi khi ngat sau tu thu k-1
        if tu[k - 1].endswith(_DAU_NGAT):
            return 0.0
        p = tong * 0.15
        if tu[k - 1].lower() in _TU_NOI:  # khong de dong ket thuc bang tu noi
            p += tong * 0.2
        return p

    tot, chi_phi_tot = None, None
    for so in range(2, toi_da_dong + 1):
        ung_vien = []
        if so == 2:
            ung_vien = [(k,) for k in range(1, n)]
        else:
            ung_vien = [(k, m) for k in range(1, n - 1) for m in range(k + 1, n)]
        for cat in ung_vien:
            moc = (0,) + cat + (n,)
            dong = [(moc[i], moc[i + 1]) for i in range(len(moc) - 1)]
            rr = [R(a, b) for a, b in dong]
            if max(rr) > rong_toi_da:
                continue
            cp = max(rr) + (max(rr) - min(rr)) * 0.35 + sum(phat(k) for k in cat)
            cp += sum(tong * 0.25 for a, b in dong if b - a == 1)  # tranh 1 chu le loi
            cp += (so - 2) * tong * 0.15  # it dong hon thi tot hon
            if chi_phi_tot is None or cp < chi_phi_tot:
                tot, chi_phi_tot = [" ".join(tu[a:b]) for a, b in dong], cp
        if tot:
            return tot
    return None


def bo_cuc_che(doan: list[dict], vung: dict, co_chu: float = 1.0) -> list[dict]:
    """Tinh khung nen (nam DUNG o chu goc cua tung cau) + chu Viet cho vua khung.
    Tra ve danh sach muc {bd, kt, cx, cy, bw, bh, chu(list dong)|None, fs, c_bd, c_kt, noi_truoc, noi_sau}."""
    W, H = vung["W"], vung["H"]
    cao_dong = vung.get("cao_dong") or vung["h"] / 1.6
    cau_goc = vung.get("cau") or []

    def o_goc(bd, kt):
        tot, chong = None, 0.0
        for c in cau_goc:
            ov = min(kt, c["kt"]) - max(bd, c["bd"])
            if ov > chong:
                tot, chong = c, ov
        if tot:
            return tot["x0"], tot["y0"], tot["x1"], tot["y1"]
        return vung["x"], vung["y"], vung["x"] + vung["w"], vung["y"] + vung["h"]

    dem = cao_dong * 0.22

    def khung_cua(gx0, gy0, gx1, gy1):
        return max(0, gx0 - dem), max(0, gy0 - dem * 0.7), min(W, gx1 + dem), min(H, gy1 + dem * 0.7)

    lech = 1.0 / float(vung.get("fps") or 3)  # phu de hien giua 2 khung quet -> mo khung som 1 nhip
    fs_chung = max(H * 0.022, min(cao_dong * 0.85 * co_chu, H * (0.05 if H > W else 0.065)))
    rong_dong = W * (0.86 if H > W else 0.78)

    def cau_chong(bd, kt):
        tot, chong = None, 0.0
        for c in cau_goc:
            ov = min(kt, c["kt"]) - max(bd, c["bd"])
            if ov > chong:
                tot, chong = c, ov
        return tot

    # 1) Tinh khung + chu cho tung cau Viet; cau goc khong co cau Viet nao trung -> khung che rong
    muc, da_dung = [], set()
    for d in doan:
        chu = " ".join(d["viet"].replace("\n", " ").split())
        if not chu:
            continue
        c = cau_chong(d["bd"], d["kt"])
        mo_som = bool(c) and id(c) not in da_dung  # chi cau Viet dau tien cua 1 cau goc moi mo khung som
        if c:
            da_dung.add(id(c))
        gx0, gy0, gx1, gy1 = o_goc(d["bd"], d["kt"])
        fs = fs_chung
        dong = ngat_dong_thong_minh(chu, fs, rong_dong)
        while dong is None and fs > H * 0.018:  # cau qua dai: nho chu dan
            fs *= 0.92
            dong = ngat_dong_thong_minh(chu, fs, rong_dong)
        if dong is None:
            dong = _chia_dong(chu, 3)
        rong_chu = max(_do_rong(l, fs) for l in dong)
        cao_chu = len(dong) * fs * 1.16
        kx0, ky0, kx1, ky1 = khung_cua(gx0, gy0, gx1, gy1)
        bw = min(W - 8, max(kx1 - kx0, rong_chu + fs * 1.1))
        bh = max(ky1 - ky0, cao_chu + fs * 0.5)
        cx = min(max(4 + bw / 2, (gx0 + gx1) / 2), W - 4 - bw / 2)
        day = min(H - 4, ky1)
        k_bd = min(d["bd"], c["bd"] - lech) if mo_som else d["bd"]
        k_kt = max(d["kt"], c["kt"] + lech * 0.5) if c else d["kt"]
        muc.append({"bd": max(0, k_bd), "kt": k_kt, "cx": cx, "cy": day - bh / 2, "bw": bw, "bh": bh,
                    "chu": dong, "fs": fs, "c_bd": d["bd"], "c_kt": d["kt"]})
    for c in cau_goc:
        if id(c) in da_dung:
            continue
        kx0, ky0, kx1, ky1 = khung_cua(c["x0"], c["y0"], c["x1"], c["y1"])
        muc.append({"bd": max(0, c["bd"] - lech), "kt": c["kt"] + lech * 0.5, "cx": (kx0 + kx1) / 2,
                    "cy": (ky0 + ky1) / 2, "bw": kx1 - kx0, "bh": ky1 - ky0, "chu": None})
    muc.sort(key=lambda m: m["bd"])

    # 2) Noi cac khung sat nhau thanh mot mach: khong tat-bat lai giua 2 cau (het khung "khung khung")
    NOI = 0.6
    for i in range(len(muc) - 1):
        a_, b_ = muc[i], muc[i + 1]
        if b_["bd"] - a_["kt"] < NOI:
            a_["kt"] = b_["bd"]
            a_["noi_sau"] = b_["noi_truoc"] = True
    return muc


def ghi_ass_che(doan: list[dict], p: Path, vung: dict, do_dam: float = 1.0, co_chu: float = 1.0,
                vien_mo: bool = False, mau: str = "trang"):
    W, H = vung["W"], vung["H"]
    alpha = f"{int(round(255 * (1 - do_dam))):02X}"
    muc = bo_cuc_che(doan, vung, co_chu)

    # 3) Ve: khung co chuyen kich thuoc/vi tri muot tu cau truoc, mo dan o dau/cuoi mach; chu hien dan
    dong_ass, CHUYEN = [], 120
    truoc = None
    for m in muc:
        bw, bh = int(m["bw"]), int(m["bh"])
        r = int(min(bw, bh) * 0.18)
        hinh = (f"m {r} 0 l {bw - r} 0 b {bw} 0 {bw} 0 {bw} {r} l {bw} {bh - r} b {bw} {bh} {bw} {bh} "
                f"{bw - r} {bh} l {r} {bh} b 0 {bh} 0 {bh} 0 {bh - r} l 0 {r} b 0 0 0 0 {r} 0")
        vao = 0 if m.get("noi_truoc") else 120
        ra = 0 if m.get("noi_sau") else 140
        if m.get("noi_truoc") and truoc:
            sx, sy = truoc["bw"] / max(m["bw"], 1) * 100, truoc["bh"] / max(m["bh"], 1) * 100
            vi_tri = (f"\\move({int(truoc['cx'])},{int(truoc['cy'])},{int(m['cx'])},{int(m['cy'])},0,{CHUYEN})"
                      f"\\fscx{sx:.0f}\\fscy{sy:.0f}\\t(0,{CHUYEN},\\fscx100\\fscy100)")
        else:
            vi_tri = f"\\pos({int(m['cx'])},{int(m['cy'])})"
        # mo dan bang \\t tren do trong suot (\\fad tren hinh ve bi loi o mot so ban libass tren Windows)
        dai_ms = max(1, int((m["kt"] - m["bd"]) * 1000))
        mo = f"\\1a&HFF&\\t(0,{vao},\\1a&H{alpha}&)" if vao else f"\\1a&H{alpha}&"
        tat = f"\\t({max(0, dai_ms - ra)},{dai_ms},\\1a&HFF&)" if ra else ""
        dong_ass.append(f"Dialogue: 0,{_ass_tg(m['bd'])},{_ass_tg(m['kt'])},Khung,,0,0,0,,"
                        f"{{\\an5{vi_tri}{mo}{tat}\\p1}}{hinh}{{\\p0}}")
        if m["chu"]:
            noi = "\\N".join(m["chu"])
            t_chu = m["c_bd"] + (CHUYEN * 0.8 / 1000 if m.get("noi_truoc") else 0)  # chu hien khi khung da gan du co
            t_het = min(m["c_kt"], m["kt"]) if m.get("noi_sau") else m["c_kt"]  # tat chu truoc khi khung doi co
            dong_ass.append(f"Dialogue: 1,{_ass_tg(t_chu)},{_ass_tg(t_het)},Chu,,0,0,0,,"
                            f"{{\\an5\\pos({int(m['cx'])},{int(m['cy'])})\\fad(90,70)\\fs{max(1, int(m['fs']))}\\q2}}{noi}")
        truoc = m
    noi_dung = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Khung,Arial,20,{MAU_KHUNG.get(mau, MAU_KHUNG["trang"])[0]},&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Chu,Arial,40,{MAU_KHUNG.get(mau, MAU_KHUNG["trang"])[1]},&H00000000,{MAU_KHUNG.get(mau, MAU_KHUNG["trang"])[0]},&H00000000,-1,0,0,0,100,100,0,0,1,{0 if mau == "trang" else 0.8},0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(dong_ass) + "\n"
    p.write_text(noi_dung, encoding="utf-8")
    return p


# ------------------------------------------------------------------ 5. tach loi

def tach_loi(wav: Path, tm: Path, cb=None) -> Path | None:
    log(cb, "Tach loi goc / nhac nen bang Demucs...")
    try:
        chay([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs", "-o", str(tm), str(wav)])
        nen = tm / "htdemucs" / wav.stem / "no_vocals.wav"
        don_vram()
        return nen if nen.exists() else None
    except Exception as e:
        log(cb, "  (Demucs lỗi, chuyển sang giảm nhỏ tiếng gốc. Chi tiết đã ghi vào nhat_ky.log)")
        try:
            with open(NHAT_KY, "a", encoding="utf-8") as f:
                f.write("---- DEMUCS LOI CHI TIET ----\n" + str(e)[-3000:] + "\n----\n")
        except Exception:
            pass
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


def thuyet_minh(doan, giong: Path, tong_giay: float, toc_toi_da: float, tm: Path, cb=None,
                luu_cau: Path | None = None) -> np.ndarray:
    """luu_cau: neu co, luu tung cau doc thanh file rieng (de chinh tung cau trong Remotion)."""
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
    ds_cau = []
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
        if luu_cau is not None:
            ds_cau.append({"i": i, "bd": bat_dau, "dai": len(a) / sr, "a": a})
        cuoi_truoc = bat_dau + len(a) / sr
        if (i + 1) % 10 == 0:
            log(cb, f"  {i + 1}/{len(doan)} cau")
    del bd
    don_vram()
    if luu_cau is not None:  # cung muc chuan hoa nhu ban tron (dinh 0.85)
        luu_cau.mkdir(parents=True, exist_ok=True)
        for f in luu_cau.glob("tm_*.wav"):
            f.unlink()
        dinh = float(np.max(np.abs(rong))) + 1e-9
        for c in ds_cau:
            c["file"] = f"tm_{c['i'] + 1:03d}.wav"
            ghi_wav(luu_cau / c["file"], c.pop("a") / dinh * 0.85, sr)
        (luu_cau / "ds.json").write_text(json.dumps(ds_cau, ensure_ascii=False, indent=1), encoding="utf-8")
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


def xuat_video(video: Path, am: Path, srt: Path | None, ra: Path, info: dict, cb=None, vung: dict | None = None,
               doan: list | None = None, kieu_che: str = "khung", do_dam: float = 1.0, co_chu: float = 1.0,
               mau: str = "trang"):
    doc = info["h"] > info["w"]
    loc = []
    ass = None
    if vung:
        x, y, w, h = vung["x"], vung["y"], vung["w"], vung["h"]
        if kieu_che == "mo" or srt is None:  # "Chi lam mo", hoac khong co Vietsub de dat khung
            # lam mo vung chu goc (duoi khung nen), chi trong cac doan dang co phu de goc
            lr, cr = max(1, min(18, h // 2 - 1)), max(1, min(9, h // 4 - 1))
            cau = vung.get("cau") or []
            if cau:  # lam mo dai phu de (rong toan cac vi tri) chi khi co chu goc
                ymin = max(0, int(min(c["y0"] for c in cau) - 6) // 2 * 2)
                ymax = min(info["h"], int(max(c["y1"] for c in cau) + 6) // 2 * 2)
                xmin = max(0, int(min(c["x0"] for c in cau) - 10) // 2 * 2)
                xmax = min(info["w"], int(max(c["x1"] for c in cau) + 10) // 2 * 2)
                x, y, w, h = xmin, ymin, max(2, xmax - xmin), max(2, ymax - ymin)
                lr, cr = max(1, min(18, h // 2 - 1)), max(1, min(9, h // 4 - 1))
                moc = "+".join(f"between(t,{c['bd'] - 0.05:.2f},{c['kt'] + 0.05:.2f})" for c in cau)
            else:
                moc = "+".join(f"between(t,{d['bd'] - 0.05:.2f},{d['kt'] + 0.05:.2f})" for d in (doan or []))
            bat = f":enable='{moc}'" if moc else ""
            loc.append(f"[0:v]crop={w}:{h}:{x}:{y},boxblur=lr={lr}:lp=4:cr={cr}:cp=4[mo];[0:v][mo]overlay={x}:{y}{bat}")
        if srt is not None and doan:
            ass = ghi_ass_che(doan, srt.with_suffix(".ass"), vung,
                              do_dam=do_dam if kieu_che == "khung" else min(do_dam, 0.45), co_chu=co_chu, mau=mau)
            loc.append(f"subtitles={ass.name}" if loc else f"[0:v]subtitles={ass.name}")
            if len(loc) == 2:
                loc = [loc[0] + "," + loc[1]]
    elif srt is not None:
        co = int((10 if doc else 17) * co_chu)
        le = 60 if doc else 25
        style = (f"FontName=Arial,FontSize={co},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
                 f"BorderStyle=1,Outline=1.6,Shadow=0.6,Bold=1,MarginV={le}")
        loc.append(f"subtitles={srt.name}:force_style='{style}'")
    co_so = [ffmpeg(), "-y", "-i", str(video), "-i", str(am)]
    duoi = ["-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(ra)]
    if not loc:
        chay(co_so + ["-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy"] + duoi)
        return
    if vung:
        do_thi = ",".join(loc) + "[v]"
        bo_loc = ["-filter_complex", do_thi, "-map", "[v]", "-map", "1:a:0"]
    else:
        bo_loc = ["-vf", loc[0], "-map", "0:v:0", "-map", "1:a:0"]
    log(cb, "Xuất video" + (" (che phụ đề gốc)" if vung else "") + " bằng NVENC...")
    thu_muc = srt.parent if srt is not None else ra.parent
    try:
        chay(co_so + bo_loc + ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21"] + duoi, cwd=thu_muc)
    except RuntimeError:
        log(cb, "  NVENC không dùng được -> dùng libx264 (chậm hơn)")
        chay(co_so + bo_loc + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"] + duoi, cwd=thu_muc)
