# -*- coding: utf-8 -*-
"""
Studio Viet <-> Remotion: bien ket qua Buoc 2 thanh mot "ban dung" mo duoc trong Remotion Studio.

- Moi cau Vietsub = 1 khoi KhungPhuDe rieng (sua chu, vi tri, kich thuoc, co chu, mau, thoi gian).
- Moi cau thuyet minh = 1 khoi Audio rieng (keo doi cho, cat, chinh am luong).
- Am nen va video goc nam tren cac dong rieng.
Ban dung luu o remotion_edit/src/du_an/<ma>.tsx; Studio ghi thang cac chinh sua vao file nay.
"""
import hashlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import xu_ly as X

GOC = Path(__file__).resolve().parent
RM = GOC / "remotion_edit"
CONG = 3123


def ma_du_an(tm: Path) -> str:
    """Ma composition (chi chu, so, gach ngang) tu ten thu muc du an."""
    ascii_ = re.sub(r"[^a-zA-Z0-9]+", "-", tm.name).strip("-")[:28] or "du-an"
    return f"{ascii_}-{hashlib.md5(tm.name.encode('utf-8')).hexdigest()[:6]}"


def _lien_ket(nguon: Path, dich: Path):
    dich.parent.mkdir(parents=True, exist_ok=True)
    if dich.exists():
        dich.unlink()
    try:
        os.link(nguon, dich)  # khong ton dung luong neu cung o dia
    except OSError:
        shutil.copy2(nguon, dich)


def _chu_jsx(s: str) -> str:
    """Chu dat thang trong JSX (Studio sua duoc): bo cac ky tu JSX dac biet."""
    s = " ".join(str(s).replace("\n", " ").split())
    return s.replace("{", "(").replace("}", ")").replace("<", "‹").replace(">", "›")


def _ten(s: str, toi_da=26) -> str:
    s = _chu_jsx(s).replace('"', "'")
    return s if len(s) <= toi_da else s[: toi_da - 1] + "…"


def _mau(mau: str, do_dam: float) -> tuple[str, str]:
    a = max(0.0, min(1.0, do_dam))
    if mau == "den":
        return f"rgba(20, 20, 20, {a:.2f})", "#FFFFFF"
    return f"rgba(244, 244, 244, {a:.2f})", "#141414"


def _khung_duoi(doan: list[dict], W: int, H: int, co_chu: float) -> list[dict]:
    """Video khong co phu de cung: Vietsub dat o vi tri phu de quen thuoc, chu trang vien den."""
    doc = H > W
    fs = H * (0.034 if doc else 0.05) * co_chu
    rong = W * (0.86 if doc else 0.8)
    day = H * (0.86 if doc else 0.93)
    muc = []
    for d in doan:
        chu = " ".join(d["viet"].replace("\n", " ").split())
        if not chu:
            continue
        dong = X.ngat_dong_thong_minh(chu, fs, rong) or X._chia_dong(chu, 3)
        bh = len(dong) * fs * 1.16 + fs * 0.5
        muc.append({"bd": d["bd"], "kt": d["kt"], "cx": W / 2, "cy": day - bh / 2, "bw": rong + fs, "bh": bh,
                    "chu": dong, "fs": fs, "c_bd": d["bd"], "c_kt": d["kt"]})
    return muc


def tao_ban_dung(tm: Path, info: dict, doan: list[dict], vung: dict | None, nen_wav: Path, muc_nen_db: float,
                 co_sub: bool, co_tm: bool, kieu_che: str = "khung", do_dam: float = 1.0, co_chu: float = 1.0,
                 mau: str = "trang", cb=None) -> str:
    """Tao/ghi de ban dung Remotion cho du an. Tra ve ma composition."""
    if not (RM / "src").exists():
        raise RuntimeError("Thiếu thư mục remotion_edit.")
    ma = ma_du_an(tm)
    W, H, fps = int(info["w"]), int(info["h"]), round(float(info.get("fps") or 30), 3)
    tong = max(1, math.ceil(info["dai"] * fps))
    pub = RM / "public" / ma
    pub.mkdir(parents=True, exist_ok=True)

    # --- video goc (Remotion doc tot nhat H.264; dinh dang khac -> chuyen 1 lan)
    video = next(tm.glob("goc.*"))
    if (info.get("codec") or "").lower() in ("h264", "avc1") and video.suffix.lower() in (".mp4", ".mov", ".m4v"):
        _lien_ket(video, pub / "goc.mp4")
    else:
        X.log(cb, "  Chuyển video gốc sang H.264 cho trình chỉnh sửa (1 lần)...")
        ra = tm / "goc_h264.mp4"
        if not ra.exists():
            try:
                X.chay([X.ffmpeg(), "-y", "-i", str(video), "-map", "0:v:0", "-an", "-c:v", "h264_nvenc",
                        "-preset", "p5", "-cq", "19", str(ra)])
            except RuntimeError:
                X.chay([X.ffmpeg(), "-y", "-i", str(video), "-map", "0:v:0", "-an", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "18", str(ra)])
        _lien_ket(ra, pub / "goc.mp4")

    # --- am nen + tung cau thuyet minh
    _lien_ket(nen_wav, pub / "nen.wav")
    for f in pub.glob("tm_*.wav"):
        f.unlink()
    cau_tm = []
    ds = tm / "rm_thuyet_minh" / "ds.json"
    if co_tm and ds.exists():
        for c in json.loads(ds.read_text(encoding="utf-8")):
            _lien_ket(tm / "rm_thuyet_minh" / c["file"], pub / c["file"])
            cau_tm.append(c)
    am_nen = 0.0 if muc_nen_db <= -100 else 10 ** ((muc_nen_db - (4 if cau_tm else 0)) / 20)

    # --- bo cuc Vietsub (dung chung cach tinh voi ban xuat nhanh)
    doan_sub = doan if co_sub else [{**d, "viet": ""} for d in doan]
    if vung:
        muc = X.bo_cuc_che(doan_sub, vung, co_chu)
        nen, mau_chu = _mau(mau, do_dam if kieu_che == "khung" else min(do_dam, 0.45))
        vien, lam_mo = False, kieu_che == "mo"
    else:
        muc = _khung_duoi(doan_sub, W, H, co_chu)
        nen, mau_chu, vien, lam_mo = "rgba(0, 0, 0, 0)", "#FFFFFF", True, False

    f = lambda t: max(0, int(round(t * fps)))  # noqa: E731
    dong_sub, truoc, so = [], None, 0
    for m in muc:
        bd, kt = f(m["bd"]), f(m["kt"])
        if kt - bd < 1:
            continue
        x, y, bw, bh = m["cx"] - m["bw"] / 2, m["cy"] - m["bh"] / 2, m["bw"], m["bh"]
        if m.get("chu"):
            so += 1
            chu = _chu_jsx(" ".join(m["chu"]))
            t_chu = m["c_bd"] + (0.096 if m.get("noi_truoc") else 0)
            t_het = min(m["c_kt"], m["kt"]) if m.get("noi_sau") else m["c_kt"]
            chu_tu, chu_bot = max(0, f(t_chu) - bd), max(0, kt - f(t_het))
            ten = f"Câu {so} · {_ten(chu)}"
        else:
            chu, chu_tu, chu_bot, ten = "", 0, 0, "Che chữ gốc"
        tu = ""
        if m.get("noi_truoc") and truoc is not None:
            tu = f' tuKhung="{truoc[0]:.0f},{truoc[1]:.0f},{truoc[2]:.0f},{truoc[3]:.0f}"'
        bo_goc = int(min(bw, bh) * 0.18) if nen != "rgba(0, 0, 0, 0)" else 0
        thuoc_tinh = [f'name="{ten}"', f"from={{{bd}}}", f"durationInFrames={{{kt - bd}}}"]
        if chu_tu:
            thuoc_tinh.append(f"chuTu={{{chu_tu}}}")
        if chu_bot:
            thuoc_tinh.append(f"chuBot={{{chu_bot}}}")
        if m.get("noi_truoc"):
            thuoc_tinh.append("moVao={false}")
        if m.get("noi_sau"):
            thuoc_tinh.append("moRa={false}")
        if vien:
            thuoc_tinh.append("vienChu={true}")
        if lam_mo:
            thuoc_tinh.append("lamMo={true}")
        style = (f"style={{{{left: {x:.0f}, top: {y:.0f}, width: {bw:.0f}, height: {bh:.0f}, "
                 f"fontFamily: 'Arial', fontWeight: 700, fontSize: {m.get('fs') or 40:.0f}, color: '{mau_chu}', "
                 f"backgroundColor: '{nen}', borderRadius: {bo_goc}}}}}")
        tt = "\n".join("\t\t\t\t\t" + t for t in thuoc_tinh)
        dong_sub.append(f"\t\t\t\t<KhungPhuDe\n{tt}\n"
                        f"\t\t\t\t\t{style}{tu}\n\t\t\t\t>\n\t\t\t\t\t{chu}\n\t\t\t\t</KhungPhuDe>")
        truoc = (x, y, bw, bh)

    dong_tm = []
    for c in cau_tm:
        n = c["i"] + 1
        dong_tm.append(f'\t\t\t\t<Audio name="Thuyết minh câu {n}" src={{staticFile(\'{ma}/{c["file"]}\')}} '
                       f"from={{{f(c['bd'])}}} durationInFrames={{{max(1, math.ceil(c['dai'] * fps))}}} volume={{1}} />")

    ten_comp = "DuAn"
    noi_dung = f"""// Ban dung cua du an "{tm.name}" - tao boi Studio Viet. Remotion Studio ghi chinh sua vao day.
import {{Audio, Video}} from '@remotion/media';
import {{Composition, staticFile, Track}} from 'remotion';
import {{KhungPhuDe}} from '../KhungPhuDe';

export const {ten_comp} = () => {{
	return (
		<>
			<Video name="Video gốc" src={{staticFile('{ma}/goc.mp4')}} muted style={{{{width: '100%', height: '100%'}}}} />
			<Audio name="Âm nền" src={{staticFile('{ma}/nen.wav')}} volume={{{am_nen:.3f}}} />
			<Track name="Thuyết minh">
{chr(10).join(dong_tm) if dong_tm else ''}
			</Track>
			<Track name="Vietsub">
{chr(10).join(dong_sub) if dong_sub else ''}
			</Track>
		</>
	);
}};

export const DangKy = () => (
	<Composition
		id="{ma}"
		component={{{ten_comp}}}
		width={{{W}}}
		height={{{H}}}
		fps={{{fps:g}}}
		durationInFrames={{{tong}}}
	/>
);
"""
    file_ = RM / "src" / "du_an" / f"{ma}.tsx"
    file_.parent.mkdir(parents=True, exist_ok=True)
    if file_.exists():  # giu ban da chinh truoc do de phong can lay lai
        cu = RM / "ban_cu"
        cu.mkdir(exist_ok=True)
        shutil.copy2(file_, cu / f"{ma}-{time.strftime('%Y%m%d-%H%M%S')}.tsx.txt")
    file_.write_text(noi_dung, encoding="utf-8")
    (tm / "remotion_ma.txt").write_text(ma, encoding="utf-8")
    cap_nhat_danh_sach()
    X.log(cb, f"Đã tạo bản dựng Remotion: {so} câu Vietsub, {len(cau_tm)} câu thuyết minh (mã {ma}).")
    return ma


def cap_nhat_danh_sach():
    ds = sorted((RM / "src" / "du_an").glob("*.tsx"))
    nhap = "\n".join(f"import {{DangKy as D{i}}} from './du_an/{p.stem}';" for i, p in enumerate(ds))
    dung = "\n".join(f"\t\t<D{i} />" for i in range(len(ds)))
    (RM / "src" / "cac_du_an.tsx").write_text(
        f"// Tu dong tao boi Studio Viet - khong sua tay.\n{nhap}\n\n"
        f"export const CacDuAn = () => (\n\t<>\n{dung}\n\t</>\n);\n", encoding="utf-8")


# ------------------------------------------------------------------ chay Studio / xuat

def _npx() -> str:
    exe = shutil.which("npx.cmd" if sys.platform == "win32" else "npx") or shutil.which("npx")
    if not exe:
        raise RuntimeError("Chưa có Node.js. Chạy 9_CaiRemotion.bat.")
    return exe


def da_cai() -> bool:
    return (RM / "node_modules" / "@remotion" / "cli").exists()


def _cong_mo() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", CONG)) == 0


def mo_studio(ma: str, cb=None) -> str:
    if not da_cai():
        raise RuntimeError("Chưa cài trình chỉnh sửa Remotion. Chạy 9_CaiRemotion.bat rồi mở lại.")
    if not _cong_mo():
        X.log(cb, "Khởi động Remotion Studio (lần đầu mất 10-30 giây)...")
        co = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
        subprocess.Popen([_npx(), "remotion", "studio", "--port", str(CONG), "--no-open"], cwd=str(RM),
                         creationflags=co)
        for _ in range(120):
            if _cong_mo():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Remotion Studio không khởi động được (xem cửa sổ dòng lệnh vừa mở).")
    url = f"http://localhost:{CONG}/{ma}"
    import webbrowser
    webbrowser.open(url)
    return url


def xuat(ma: str, ra: Path, cb=None):
    """Xuat MP4 tu ban dung (da gom moi chinh sua trong Studio)."""
    if not da_cai():
        raise RuntimeError("Chưa cài trình chỉnh sửa Remotion. Chạy 9_CaiRemotion.bat.")
    lenh = [_npx(), "remotion", "render", "src/index.ts", ma, str(ra), "--codec=h264", "--crf=19",
            "--audio-codec=aac", "--log=info"]
    p = subprocess.Popen(lenh, cwd=str(RM), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    cuoi = ""
    for dong in p.stdout:
        dong = dong.strip()
        if not dong:
            continue
        cuoi = dong
        if re.search(r"Rendered|Encoded|Bundl|Download|Error|error", dong):
            X.log(cb, "  " + dong[:160])
    if p.wait() != 0 or not ra.exists():
        raise RuntimeError(f"Xuất từ Remotion thất bại: {cuoi[:300]}")
