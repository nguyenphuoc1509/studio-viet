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


def xuat(ma: str, ra: Path, cb=None, im_lang_toi_da: int = 180):
    """Xuat MP4 bang chinh Remotion (dung y het ban xem trong Studio, nhung cham). Tu dung neu bi treo."""
    import queue
    import threading
    if not da_cai():
        raise RuntimeError("Chưa cài trình chỉnh sửa Remotion. Chạy 9_CaiRemotion.bat.")
    lenh = [_npx(), "remotion", "render", "src/index.ts", ma, str(ra), "--codec=h264", "--crf=19",
            "--audio-codec=aac", "--log=info", "--timeout=120000"]
    p = subprocess.Popen(lenh, cwd=str(RM), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    hang: "queue.Queue[str | None]" = queue.Queue()

    def doc():
        for d in p.stdout:
            hang.put(d)
        hang.put(None)
    threading.Thread(target=doc, daemon=True).start()
    cuoi, moc, cuoi_luc = "", -1, time.time()
    while True:
        try:
            dong = hang.get(timeout=5)
        except queue.Empty:
            if time.time() - cuoi_luc > im_lang_toi_da:
                p.kill()
                raise RuntimeError(f"Remotion đứng yên {im_lang_toi_da} giây ({cuoi[:120]}) -> đã dừng. "
                                   "Dùng 'Xuất nhanh (card đồ họa)' thay thế.")
            continue
        if dong is None:
            break
        dong = dong.strip()
        if not dong:
            continue
        cuoi, cuoi_luc = dong, time.time()
        m = re.search(r"Rendered (\d+)/(\d+)", dong)
        if m:  # chi ghi moi 5%
            pt = int(m.group(1)) * 20 // max(1, int(m.group(2)))
            if pt > moc:
                moc = pt
                X.log(cb, "  " + dong[:120])
        elif re.search(r"Encoded|Bundl|Download|Error|error", dong):
            X.log(cb, "  " + dong[:160])
    if p.wait() != 0 or not ra.exists():
        raise RuntimeError(f"Xuất từ Remotion thất bại: {cuoi[:300]}")


# ------------------------------------------------------------------ xuat nhanh (ffmpeg + NVENC) tu ban da chinh

def doc_ban_dung(ma: str) -> dict:
    node = shutil.which("node.exe" if sys.platform == "win32" else "node") or shutil.which("node")
    if not node:
        raise RuntimeError("Chưa có Node.js. Chạy 9_CaiRemotion.bat.")
    r = subprocess.run([node, "doc_ban_dung.cjs", str(RM / "src" / "du_an" / f"{ma}.tsx")], cwd=str(RM),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("Không đọc được bản đã chỉnh: " + (r.stderr or "")[-300:])
    return json.loads(r.stdout)


def _so(v, mac_dinh=0.0):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str):
        m = re.match(r"^\s*(-?[\d.]+)", v)
        if m:
            return float(m.group(1))
    return mac_dinh


def _mau_ass(css: str, mac_dinh=(255, 255, 255, 1.0)):
    """'#RRGGBB' / 'rgba(r,g,b,a)' / 'white' -> (&HBBGGRR&, alpha 0..1)."""
    ten = {"white": "#ffffff", "black": "#000000", "transparent": "rgba(0,0,0,0)"}
    css = ten.get(str(css or "").strip().lower(), str(css or ""))
    r, g, b, a = mac_dinh
    m = re.match(r"#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?$", css.strip())
    if m:
        r, g, b = (int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
        a = int(m.group(2), 16) / 255 if m.group(2) else 1.0
    m = re.match(r"rgba?\(([^)]*)\)", css.replace(" ", ""))
    if m:
        ps = m.group(1).split(",")
        r, g, b = (int(float(x)) for x in ps[:3])
        a = float(ps[3]) if len(ps) > 3 else 1.0
    return f"&H{b:02X}{g:02X}{r:02X}&", max(0.0, min(1.0, a))


def _hinh_bo_goc(w: int, h: int, r: int) -> str:
    r = max(0, min(r, w // 2, h // 2))
    return (f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} "
            f"{w - r} {h} l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")


def _ghi_ass(khoi: list[dict], fps: float, W: int, H: int, p: Path) -> list[tuple]:
    """Ve lai cac khoi KhungPhuDe thanh ASS (giong ban xem trong Studio). Tra ve vung can lam mo."""
    a2 = lambda a: f"&H{int(round(255 * (1 - a))):02X}&"  # noqa: E731
    dong, mo = [], []
    for k in khoi:
        if k.get("hidden") is True:
            continue
        st = k.get("style") if isinstance(k.get("style"), dict) else {}
        bd = _so(k.get("from")) / fps
        dai = _so(k.get("durationInFrames"), 1) / fps
        kt = bd + dai
        x, y = _so(st.get("left")), _so(st.get("top"))
        w, h = max(2.0, _so(st.get("width"), 600)), max(2.0, _so(st.get("height"), 100))
        tl = str(st.get("translate") or "").replace("px", "").split()
        if len(tl) >= 2:
            x, y = x + _so(tl[0]), y + _so(tl[1])
        sc = str(st.get("scale") if st.get("scale") is not None else "1").split()
        sx = _so(sc[0], 1.0)
        sy = _so(sc[1], sx) if len(sc) > 1 else sx
        cx, cy = x + w / 2, y + h / 2
        w, h = w * sx, h * sy
        do_mo = _so(st.get("opacity"), 1.0) if st.get("opacity") is not None else 1.0
        fs = _so(st.get("fontSize"), 40) * sy
        mau_nen, a_nen = _mau_ass(st.get("backgroundColor") or "transparent", (0, 0, 0, 0.0))
        mau_chu, a_chu = _mau_ass(st.get("color") or "#ffffff")
        bo = int(_so(st.get("borderRadius")) * min(sx, sy))
        vao = 120 if k.get("moVao", True) is not False else 0
        ra_ = 140 if k.get("moRa", True) is not False else 0
        dai_ms = max(1, int(dai * 1000))
        if k.get("lamMo") is True:
            mo.append((x, y, w, h, bd, kt))
        if a_nen * do_mo > 0.001:
            an = a2(a_nen * do_mo)
            vi_tri = f"\\pos({int(cx)},{int(cy)})"
            tu = str(k.get("tuKhung") or "").split(",")
            if not vao and len(tu) == 4:
                try:
                    tx, ty, tw, th = (float(v) for v in tu)
                    vi_tri = (f"\\move({int(tx + tw / 2)},{int(ty + th / 2)},{int(cx)},{int(cy)},0,120)"
                              f"\\fscx{tw / w * 100:.0f}\\fscy{th / h * 100:.0f}\\t(0,120,\\fscx100\\fscy100)")
                except ValueError:
                    pass
            hien = f"\\1a&HFF&\\t(0,{vao},\\1a{an})" if vao else f"\\1a{an}"
            tat = f"\\t({max(0, dai_ms - ra_)},{dai_ms},\\1a&HFF&)" if ra_ else ""
            dong.append(f"Dialogue: 0,{X._ass_tg(bd)},{X._ass_tg(kt)},Khung,,0,0,0,,"
                        f"{{\\an5{vi_tri}\\1c{mau_nen}{hien}{tat}\\p1}}{_hinh_bo_goc(int(w), int(h), bo)}{{\\p0}}")
        chu = " ".join(str(k.get("chu") or "").split())
        if chu and a_chu * do_mo > 0.001:
            t0 = bd + _so(k.get("chuTu")) / fps
            t1 = kt - _so(k.get("chuBot")) / fps
            if t1 - t0 < 0.05:
                continue
            ds = X.ngat_dong_thong_minh(chu, fs, max(10.0, w - fs * 0.6)) or X._chia_dong(chu, 3)
            vien = f"\\bord{max(1, fs * 0.08):.1f}\\3c&H000000&" if k.get("vienChu") is True else "\\bord0"
            dam = "\\b1" if _so(st.get("fontWeight"), 700) >= 600 else "\\b0"
            fn = str(st.get("fontFamily") or "Arial").split(",")[0].strip("'\" ")
            dong.append(f"Dialogue: 1,{X._ass_tg(t0)},{X._ass_tg(t1)},Chu,,0,0,0,,"
                        f"{{\\an5\\pos({int(cx)},{int(cy)})\\fad(90,70)\\fn{fn}{dam}\\fs{max(1, int(fs))}"
                        f"\\1c{mau_chu}\\1a{a2(a_chu * do_mo)}{vien}\\q2}}" + "\\N".join(ds))
    p.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Khung,Arial,20,&H00FFFFFF,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Chu,Arial,40,&H00FFFFFF,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(dong) + "\n", encoding="utf-8")
    return mo


def _doc_am(f: Path, sr_ra: int):
    import numpy as np
    a, sr = X.doc_wav(f)
    if a.ndim == 1:
        a = a[:, None]
    if a.shape[1] == 1:
        a = np.repeat(a, 2, axis=1)
    if sr != sr_ra:
        try:
            import torch
            import torchaudio.functional as F
            a = F.resample(torch.from_numpy(np.ascontiguousarray(a.T)), sr, sr_ra).numpy().T
        except Exception:
            n = int(len(a) * sr_ra / sr)
            t = np.linspace(0, len(a) - 1, n)
            a = np.stack([np.interp(t, np.arange(len(a)), a[:, c]) for c in range(2)], axis=1)
    return a.astype(np.float32)


def xuat_nhanh(ma: str, tm: Path, ra: Path, cb=None):
    """Doc ban da chinh trong Remotion roi xuat bang ffmpeg + card do hoa (nhanh nhu Buoc 2)."""
    import numpy as np
    j = doc_ban_dung(ma)
    fps = _so(j.get("fps"), 30)
    W, H = int(_so(j.get("width"), 1920)), int(_so(j.get("height"), 1080))
    tong = _so(j.get("durationInFrames"), 1) / fps
    canh_bao = list(j.get("canhBao") or [])
    for k in j["khoi"]:
        for ten, v in k.items():
            if isinstance(v, dict) and "bieuThuc" in v:
                canh_bao.append(f"{k.get('name')}: '{ten}' có hiệu ứng/keyframe -> xuất nhanh dùng giá trị mặc định")
        if k["loai"] != "KhungPhuDe" and _so(k.get("playbackRate"), 1) != 1:
            canh_bao.append(f"{k.get('name')}: đổi tốc độ phát chưa hỗ trợ ở xuất nhanh")
    for c in canh_bao[:8]:
        X.log(cb, "  ⚠ " + c)
    if canh_bao:
        X.log(cb, "  (Muốn đúng 100% những chỗ trên: dùng 'Xuất bằng Remotion'.)")

    # 1) am thanh: dat tung khoi Audio dung vi tri/doan cat/am luong nhu trong Studio
    sr = X.SR_RA
    tron = np.zeros((int((tong + 1) * sr), 2), dtype=np.float32)
    so_am = 0
    for k in j["khoi"]:
        if k["loai"] != "Audio" or k.get("hidden") is True or not isinstance(k.get("src"), dict):
            continue
        f = RM / "public" / str(k["src"].get("file", ""))
        if not f.exists():
            X.log(cb, f"  ⚠ Thiếu file âm thanh {f.name}")
            continue
        a = _doc_am(f, sr)
        dau = int(_so(k.get("trimBefore")) / fps * sr)
        a = a[dau:]
        if k.get("durationInFrames") is not None:
            a = a[: int(_so(k.get("durationInFrames")) / fps * sr)]
        vol = _so(k.get("volume"), 1.0) if not isinstance(k.get("volume"), dict) else 1.0
        if k.get("muted") is True:
            vol = 0.0
        vt = int(_so(k.get("from")) / fps * sr)
        n = max(0, min(len(a), len(tron) - vt))
        tron[vt:vt + n] += a[:n] * vol
        so_am += 1
    dinh = float(np.max(np.abs(tron))) if len(tron) else 0.0
    if dinh > 0.98:
        tron = np.tanh(tron / 0.98) * 0.98
    am = tm / "am_da_chinh.wav"
    X.ghi_wav(am, tron[: int(tong * sr)], sr)

    # 2) phu de + khung che
    ass = tm / "da_chinh.ass"
    khung = [k for k in j["khoi"] if k["loai"] == "KhungPhuDe"]
    mo = _ghi_ass(khung, fps, W, H, ass)
    X.log(cb, f"Đọc bản đã chỉnh: {len(khung)} khối Vietsub, {so_am} khối âm thanh.")

    # 3) ghep bang ffmpeg (NVENC, khong duoc thi CPU)
    video = RM / "public" / ma / "goc.mp4"
    loc = "[0:v]"
    if mo:  # lam mo dai phu de o cac doan co khoi "Lam mo"
        x0 = max(0, int(min(m[0] for m in mo)) // 2 * 2)
        y0 = max(0, int(min(m[1] for m in mo)) // 2 * 2)
        x1 = min(W, int(max(m[0] + m[2] for m in mo)) // 2 * 2)
        y1 = min(H, int(max(m[1] + m[3] for m in mo)) // 2 * 2)
        w_, h_ = max(2, x1 - x0), max(2, y1 - y0)
        lr = max(1, min(18, h_ // 2 - 1))
        moc = "+".join(f"between(t,{m[4]:.2f},{m[5]:.2f})" for m in mo)
        loc = (f"[0:v]crop={w_}:{h_}:{x0}:{y0},boxblur=lr={lr}:lp=4[mo];"
               f"[0:v][mo]overlay={x0}:{y0}:enable='{moc}',")
    do_thi = (loc if mo else "[0:v]") + f"subtitles={ass.name}[v]"
    co_so = [X.ffmpeg(), "-y", "-i", str(video), "-i", str(am), "-filter_complex", do_thi,
             "-map", "[v]", "-map", "1:a:0"]
    duoi = ["-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(ra)]
    X.log(cb, "Xuất video bằng card đồ họa (NVENC)...")
    try:
        X.chay(co_so + ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21"] + duoi, cwd=tm)
    except RuntimeError:
        X.log(cb, "  NVENC không dùng được -> dùng CPU (chậm hơn)")
        X.chay(co_so + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"] + duoi, cwd=tm)
