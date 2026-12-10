# -*- coding: utf-8 -*-
"""
Doc van ban dai bang giong clone (VieNeu-TTS v3 Turbo) -> .wav + .srt
Ban "tu nhien nhat":
  1. Chuan hoa van ban (so, ngay, %, don vi, tu_dien.txt) -> khong vap so lieu
  2. Chia doan theo cau/doan van, giu ngu canh de ngu dieu tu nhien
  3. Dang ky giong 1 lan -> am sac dong nhat suot bai
  4. Tu kiem tra moi cau bang nhan dang giong noi tieng Viet (PhoWhisper):
     cau doc sai/vap/lap/bi cat -> tu doc lai, giu ban tot nhat
  5. Cat khoang lang thua dau/cuoi cau, fade chong tieng "tach"
  6. Nghi theo dau cau: phay ngan, cham vua, xuong dong dai (co dao dong nhe)
  7. Can am luong ve muc chuan YouTube, chong vo tieng
  8. Phu de .srt theo tung cau, ngat dong <= 42 ky tu

Tuy chon:
  --giong giong_mau/x.wav   chon giong mau (mac dinh: file dau tien)
  --kiem-tra 0|1             tat/bat tu kiem tra loi doc (mac dinh 1)
  --so-lan 3                 so lan doc lai toi da cho cau loi
  --toc-nghi 1.0             he so do dai khoang nghi (0.8 = nhanh hon)
  --max 200                  ky tu toi da moi doan
  --thu-giong                doc 1 doan mau bang TAT CA giong trong giong_mau/ de so sanh
"""
import argparse
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

from chuan_hoa import chuan_hoa, nap_tu_dien

GOC = Path(__file__).resolve().parent
DUOI_AM = {".wav", ".mp3", ".flac", ".m4a", ".ogg"}
SR_ASR = 16000

DOAN_THU = ("Xin chào các bạn, hôm nay mình sẽ kể cho các bạn nghe một câu chuyện thú vị. "
            "Năm 2025, có hơn 1.200 người đã tham gia thử thách này, nhưng chỉ 15% hoàn thành! "
            "Vì sao vậy? Hãy cùng tìm hiểu nhé.")

# ------------------------------------------------------------------ van ban

def chia_doan(vb: str, toi_da: int) -> list[tuple[str, str]]:
    """Tra ve [(doan, kieu_nghi_sau)] voi kieu: 'phay' | 'cau' | 'doan'."""
    kq = []
    doan_van = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n|\n", vb.replace("\r", ""))]
    for p in filter(None, doan_van):
        cau_list = [c.strip() for c in re.split(r"(?<=[.!?;:])\s+", p) if c.strip()]
        manh = []
        for cau in cau_list:
            if len(cau) <= toi_da:
                manh.append(cau)
                continue
            hien = ""
            for ph in [x.strip() for x in re.split(r"(?<=,)\s+", cau) if x.strip()]:
                while len(ph) > toi_da:
                    vt = ph.rfind(" ", 0, toi_da)
                    vt = vt if vt > 0 else toi_da
                    manh.append((hien + " " + ph[:vt]).strip() + ",")
                    hien, ph = "", ph[vt:].strip()
                if hien and len(hien) + len(ph) + 1 > toi_da:
                    manh.append(hien)
                    hien = ph
                else:
                    hien = f"{hien} {ph}".strip()
            if hien:
                manh.append(hien)
        # gop cau ngan lien nhau (ngu dieu lien mach hon), nhung khong vuot toi_da
        gop = []
        for m in manh:
            if gop and len(gop[-1]) + 1 + len(m) <= toi_da * 0.6 and len(m) < 60:
                gop[-1] = f"{gop[-1]} {m}"
            else:
                gop.append(m)
        for i, g in enumerate(gop):
            if i == len(gop) - 1:
                kieu = "doan"
            elif g.endswith(","):
                kieu = "phay"
            else:
                kieu = "cau"
            kq.append((g, kieu))
    return kq


def chuan_so_sanh(s: str) -> str:
    s = unicodedata.normalize("NFC", s.lower())
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def ty_le_loi(dich: str, nghe: str) -> float:
    """CER (Levenshtein theo ky tu) giua van ban mong muon va ban nghe lai."""
    a, b = chuan_so_sanh(dich), chuan_so_sanh(nghe)
    if not a:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1] / len(a)

# ------------------------------------------------------------------ am thanh

def ve_numpy(a) -> np.ndarray:
    if hasattr(a, "detach"):
        a = a.detach().cpu().numpy()
    return np.asarray(a, dtype=np.float32).squeeze()


def cat_lang(a: np.ndarray, sr: int, nguong_db: float = -42.0, chua_ms: int = 60) -> np.ndarray:
    """Cat khoang lang thua dau/cuoi, chua lai le nho, fade 12ms."""
    if a.size == 0:
        return a
    khung = int(sr * 0.01)
    n = len(a) // khung
    if n < 3:
        return a
    e = np.sqrt(np.mean(a[: n * khung].reshape(n, khung) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(e / (e.max() + 1e-12))
    co_tieng = np.where(db > nguong_db)[0]
    if co_tieng.size == 0:
        return a
    chua = int(sr * chua_ms / 1000)
    dau = max(0, co_tieng[0] * khung - chua)
    cuoi = min(len(a), (co_tieng[-1] + 1) * khung + chua)
    a = a[dau:cuoi].copy()
    f = min(int(sr * 0.012), len(a) // 4)
    if f > 0:
        r = np.linspace(0, 1, f, dtype=np.float32)
        a[:f] *= r
        a[-f:] *= r[::-1]
    return a


def nghi(kieu: str, sr: int, he_so: float) -> np.ndarray:
    giay = {"phay": 0.22, "cau": 0.42, "doan": 0.80}[kieu] * he_so * random.uniform(0.9, 1.1)
    return np.zeros(int(sr * giay), dtype=np.float32)


def can_am_luong(a: np.ndarray, sr: int, muc_lufs: float = -16.0) -> np.ndarray:
    try:
        import pyloudnorm as pyln
        lufs = pyln.Meter(sr).integrated_loudness(a)
        a = a * (10 ** ((muc_lufs - lufs) / 20))
    except Exception:  # xap xi bang RMS cua phan co tieng
        song = a[np.abs(a) > 0.01]
        rms = float(np.sqrt(np.mean(song ** 2))) if song.size else 0.0
        if rms > 0:
            a = a * (10 ** ((muc_lufs - 3) / 20) / rms)
    dinh = float(np.max(np.abs(a))) if a.size else 0.0
    tran = 10 ** (-1.0 / 20)  # dinh toi da -1 dBFS
    if dinh > tran:  # nen mem phan dinh thay vi cat
        a = np.tanh(a / tran) * tran
    return a.astype(np.float32)


def ghi_wav(p: Path, a: np.ndarray, sr: int) -> None:
    import wave
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2")
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def doc_wav(p: Path):
    try:
        import soundfile as sf
        a, sr = sf.read(str(p), dtype="float32", always_2d=True)
        return a.mean(axis=1), sr
    except Exception:
        return None, None

# ------------------------------------------------------------------ phu de

def gio_srt(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s2, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s2:02d},{ms:03d}"


def ngat_dong(s: str, toi_da: int = 42) -> str:
    if len(s) <= toi_da:
        return s
    giua = len(s) // 2
    vt = min((i for i, c in enumerate(s) if c == " "), key=lambda i: abs(i - giua), default=giua)
    return s[:vt].strip() + "\n" + s[vt:].strip()

# ------------------------------------------------------------------ chinh

class BoDoc:
    def __init__(self, kiem_tra: bool):
        import torch
        from vieneu import Vieneu
        self.torch = torch
        gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        print(f"GPU: {gpu or 'KHONG CO - dang chay CPU (cham)'}")
        print("Nap VieNeu-TTS v3 Turbo...")
        self.tts = Vieneu()
        self.sr = int(getattr(self.tts, "sample_rate", 0) or getattr(self.tts, "sr", 0) or 48000)
        self.asr = None
        if kiem_tra:
            try:
                from transformers import pipeline
                print("Nap bo kiem tra loi doc PhoWhisper (lan dau tai ~500MB)...")
                self.asr = pipeline("automatic-speech-recognition", model="vinai/PhoWhisper-small",
                                    device=0 if gpu else -1,
                                    torch_dtype=torch.float16 if gpu else torch.float32)
            except Exception as e:
                print(f"(Khong nap duoc bo kiem tra, van doc binh thuong: {e})")
        self.giong_kw = {}

    def dung_giong(self, mau: Path, thu_muc_tam: Path):
        sach = mau
        try:
            out = thu_muc_tam / f"_sach_{mau.stem}.wav"
            self.tts.denoise(str(mau), out_path=str(out))
            if out.exists():
                sach = out
        except Exception as e:
            print(f"(Bo qua loc nhieu giong mau: {e})")
        a, sr = doc_wav(sach)
        if a is not None:
            dai = len(a) / sr
            if dai < 3 or dai > 10:
                print(f"  CANH BAO: giong mau dai {dai:.1f}s - tot nhat 5-8 giay.")
        ten = f"clone_{mau.stem}"
        try:
            self.tts.add_voice(ten, str(sach))
            self.giong_kw = {"voice": ten}
        except Exception:
            self.giong_kw = {"ref_audio": str(sach), "denoise": False}

    def sinh(self, vb: str) -> np.ndarray:
        return cat_lang(ve_numpy(self.tts.infer(vb, **self.giong_kw)), self.sr)

    def sinh_lo(self, ds: list[str]) -> list[np.ndarray]:
        try:
            kq = self.tts.infer_batch(ds, **self.giong_kw)
            return [cat_lang(ve_numpy(a), self.sr) for a in kq]
        except Exception:
            return [self.sinh(t) for t in ds]

    def nghe_lai(self, a: np.ndarray) -> str | None:
        if self.asr is None or a.size == 0:
            return None
        import torchaudio.functional as F
        x = F.resample(self.torch.from_numpy(a), self.sr, SR_ASR).numpy()
        return self.asr({"raw": x, "sampling_rate": SR_ASR})["text"]

    def diem(self, vb: str, a: np.ndarray) -> float:
        """Diem loi (thap = tot). Ket hop do dai bat thuong + CER nghe lai."""
        if a.size == 0:
            return 9.0
        giay, kt = len(a) / self.sr, max(len(vb), 1)
        toc = kt / giay  # tieng Viet thuong ~12-22 ky tu/giay
        phat = 0.0 if 8 <= toc <= 30 else 0.5
        nghe = self.nghe_lai(a)
        return phat + (ty_le_loi(vb, nghe) if nghe is not None else 0.0)


def doc_file(bd: BoDoc, vb_goc: str, tu_dien, args, ten: str, thu_muc_kq: Path):
    doan = chia_doan(chuan_hoa(vb_goc, tu_dien), args.max)
    print(f"\n=== {ten}: {len(doan)} doan ===")
    t0 = time.time()
    am_list = bd.sinh_lo([d for d, _ in doan])

    sua = 0
    for i, ((d, _), a) in enumerate(zip(doan, am_list)):
        tot, diem_tot = a, bd.diem(d, a)
        lan = 1
        while diem_tot > 0.12 and lan < args.so_lan:
            moi = bd.sinh(d)
            dm = bd.diem(d, moi)
            if dm < diem_tot:
                tot, diem_tot = moi, dm
            lan += 1
        if lan > 1:
            sua += 1
        am_list[i] = tot
        dau = "OK " if diem_tot <= 0.12 else "?? "
        print(f"  [{i + 1}/{len(doan)}] {dau}{len(tot) / bd.sr:5.1f}s  loi~{diem_tot:.2f}  {d[:60]}")

    manh, srt, t = [], [], 0.0
    for (d, kieu), a in zip(doan, am_list):
        if a.size == 0:
            continue
        dai = len(a) / bd.sr
        srt.append(f"{len(srt) + 1}\n{gio_srt(t)} --> {gio_srt(t + dai)}\n{ngat_dong(d.rstrip(','))}\n")
        p = nghi(kieu, bd.sr, args.toc_nghi)
        manh += [a, p]
        t += dai + len(p) / bd.sr
    if not manh:
        print("  Khong tao duoc am thanh.")
        return
    am = can_am_luong(np.concatenate(manh[:-1]), bd.sr)
    ghi_wav(thu_muc_kq / f"{ten}.wav", am, bd.sr)
    (thu_muc_kq / f"{ten}.srt").write_text("\n".join(srt), encoding="utf-8")
    print(f"  -> {ten}.wav  ({len(am) / bd.sr / 60:.1f} phut, doc lai {sua} cau, mat {(time.time() - t0) / 60:.1f} phut)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--giong")
    ap.add_argument("--kiem-tra", type=int, default=1)
    ap.add_argument("--so-lan", type=int, default=3)
    ap.add_argument("--toc-nghi", type=float, default=1.0)
    ap.add_argument("--max", type=int, default=200)
    ap.add_argument("--thu-giong", action="store_true")
    args = ap.parse_args()

    tm_giong, tm_vb, tm_kq = GOC / "giong_mau", GOC / "van_ban", GOC / "ket_qua"
    for d in (tm_giong, tm_vb, tm_kq):
        d.mkdir(exist_ok=True)
    tm_tam = tm_kq / "_tam"
    tm_tam.mkdir(exist_ok=True)
    tu_dien = nap_tu_dien(GOC / "tu_dien.txt")

    ds_giong = sorted(p for p in tm_giong.iterdir() if p.suffix.lower() in DUOI_AM)
    if not ds_giong:
        print("[LOI] Chua co file giong mau trong giong_mau/")
        return 1

    bd = BoDoc(kiem_tra=bool(args.kiem_tra))

    if args.thu_giong:
        tm_thu = tm_kq / "thu_giong"
        tm_thu.mkdir(exist_ok=True)
        print(f"\nDoc doan thu bang {len(ds_giong)} giong mau -> ket_qua/thu_giong/")
        for g in ds_giong:
            bd.dung_giong(g, tm_tam)
            doc_file(bd, DOAN_THU, tu_dien, args, f"thu_{g.stem}", tm_thu)
        print("\nNghe cac file trong ket_qua/thu_giong va giu lai giong mau hay nhat.")
        return 0

    giong = Path(args.giong) if args.giong else ds_giong[0]
    if not giong.is_absolute():
        giong = GOC / giong
    if not giong.exists():
        print(f"[LOI] Khong thay {giong}")
        return 1
    ds_txt = sorted(tm_vb.glob("*.txt"))
    if not ds_txt:
        print("[LOI] Chua co file .txt trong van_ban/")
        return 1

    print(f"Giong mau: {giong.name}")
    bd.dung_giong(giong, tm_tam)
    for txt in ds_txt:
        doc_file(bd, txt.read_text(encoding="utf-8-sig"), tu_dien, args, txt.stem, tm_kq)
    print("\nXONG. Mo thu muc ket_qua de nghe.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
