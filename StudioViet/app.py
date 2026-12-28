# -*- coding: utf-8 -*-
"""
STUDIO VIET - phan mem chay local:
  Tab 1  San de tai hot Trung Quoc (goi cong cu SanDeTai-TQ)
  Tab 2  Thuyet minh + Vietsub cho video co san tren may (giong clone VieNeu)
Mo: http://127.0.0.1:7861
"""
import json
import shutil
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

import gradio as gr
import numpy as np
import pandas as pd

import remotion_xuat as R
import xu_ly as X

GOC = Path(__file__).resolve().parent
SAN = GOC.parent / "SanDeTai-TQ"
DU_AN = GOC / "du_an"
CH = json.loads((GOC / "cau_hinh.json").read_text(encoding="utf-8-sig"))
DUOI_AM = {".wav", ".mp3", ".flac", ".m4a", ".ogg"}
COT = ["Bắt đầu", "Kết thúc", "Gốc", "Tiếng Việt", "Kiểm tra"]


def bang_dich_df(doan):
    return pd.DataFrame([[d["bd"], d["kt"], d["goc"], d["viet"], " · ".join(d.get("ghi_chu", []))] for d in doan], columns=COT)

# ---------------------------------------------------------------- san de tai

def file_xlsx_moi():
    ds = sorted((SAN / "ket_qua").glob("de_tai_*.xlsx"))
    return ds[-1] if ds else None


def doc_bang(chu_de: str):
    f = file_xlsx_moi()
    if not f:
        return pd.DataFrame(), "Chưa có dữ liệu. Bấm 'Quét ngay'."
    df = pd.read_excel(f, sheet_name="Tất cả")
    if chu_de and chu_de != "Tất cả":
        df = df[df["Chủ đề"].fillna("").str.contains(chu_de, regex=False)]
    df = df[["Điểm", "Nền tảng", "Hạng", "Tiêu đề (Việt)", "Tiêu đề gốc", "Chủ đề", "Mới", "Link"]].head(300)
    return df, f"Dữ liệu: {f.name} · {len(df)} đề tài"


def quet(chu_de):
    py = SAN / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = SAN / ".venv" / "bin" / "python"
    if not py.exists():
        yield pd.DataFrame(), "Chưa cài SanDeTai-TQ. Chạy Documents\\SanDeTai-TQ\\1_CaiDat.bat trước."
        return
    yield gr.update(), "Đang quét các bảng hot (1-3 phút)..."
    r = subprocess.run([str(py), "san_de_tai.py", "--khong-mo"], cwd=SAN, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    df, tt = doc_bang(chu_de)
    yield df, (tt if r.returncode == 0 else f"Lỗi khi quét:\n{r.stdout[-800:]}\n{r.stderr[-800:]}")


def mo_html():
    p = SAN / "ket_qua" / "bang_de_tai.html"
    if p.exists():
        webbrowser.open(p.as_uri())

# ---------------------------------------------------------------- thuyet minh

def ds_giong():
    tm = X.VOICE / "giong_mau"
    return sorted(p.name for p in tm.iterdir() if p.suffix.lower() in DUOI_AM) if tm.exists() else []


class Nhat:
    def __init__(self):
        self.dong = []

    def __call__(self, s):
        self.dong.append(f"[{datetime.now():%H:%M:%S}] {s}")

    def __str__(self):
        return "\n".join(self.dong[-40:])


MAY_AI = [("Ollama trên máy (miễn phí, offline)", "ollama"),
          ("Claude Code · Sonnet (gói Pro, không cần khóa)", "claudecode:sonnet"),
          ("Claude Code · Opus (gói Pro, tốn hạn mức hơn)", "claudecode:opus"),
          ("Claude Sonnet 5.5 (API, nhanh, rẻ hơn)", "claude-sonnet-5-5"),
          ("Claude Opus 5.5 (API, tốt nhất)", "claude-opus-5-5"),
          ("DeepL dịch + Claude Code Sonnet biên tập", "deepl+claudecode:sonnet"),
          ("DeepL dịch + Ollama biên tập", "deepl+ollama"),
          ("DeepL dịch + Claude Sonnet API biên tập", "deepl+claude-sonnet-5-5")]


def luu_khoa(k):
    k = (k or "").strip()
    if not k:
        return "Chưa nhập khóa."
    X.KHOA_CLAUDE.write_text(k, encoding="utf-8")
    return "Đã lưu khóa vào máy (khoa_claude.txt, không đưa lên GitHub)."


def luu_khoa_deepl(k):
    k = (k or "").strip()
    if not k:
        return "Chưa nhập khóa DeepL."
    X.KHOA_DEEPL.write_text(k, encoding="utf-8")
    return "Đã lưu khóa DeepL vào máy (khoa_deepl.txt, không đưa lên GitHub)."


def buoc1(file, ngon_ngu, model, phong_cach, tu_bt=True, may_ai="ollama", phu=None,
          co_sub=False, nn_sub="zh", tren=62, duoi=98, fps_sub=3, nghe_them=True):
    nk = Nhat()
    if not file:
        yield None, None, "Chọn file video trước."
        return
    src = Path(file if isinstance(file, str) else file.name)
    tm = DU_AN / f"{src.stem[:40]}_{datetime.now():%Y%m%d_%H%M%S}"
    tm.mkdir(parents=True, exist_ok=True)
    video = tm / f"goc{src.suffix.lower()}"
    shutil.copy2(src, video)
    try:
        import threading
        kq = {}

        def chay():
            try:
                t0 = time.time()
                if co_sub:
                    nk("Đọc phụ đề có sẵn trên hình (không cần nghe giọng)...")
                    d = X.doc_phu_de(video, tm, nn_sub, tren / 100, duoi / 100, fps=int(fps_sub), cb=nk)
                    if nghe_them:
                        nk("Nghe giọng ở các đoạn không có phụ đề...")
                        X.tach_am(video, tm / "am16k.wav", X.SR_ASR, 1)
                        nghe = X.nhan_dang(tm / "am16k.wav", ngon_ngu, nk, phu=phu)
                        d = X.ghep_ocr_va_nghe(d, nghe, nk)
                    if not d:
                        raise RuntimeError("Không đọc được phụ đề nào. Kiểm tra lại vùng phụ đề (thanh trượt) hoặc bỏ tích để nghe giọng.")
                else:
                    nk("Tách âm thanh...")
                    X.tach_am(video, tm / "am16k.wav", X.SR_ASR, 1)
                    nk("Nhận dạng lời nói...")
                    d = X.nhan_dang(tm / "am16k.wav", ngon_ngu, nk, phu=phu)
                nk(f"Có {len(d)} câu ({time.time() - t0:.0f}s). Đang dịch...")
                X.dich(d, model.strip(), phong_cach, nk, tu_bien_tap=tu_bt, may_ai=may_ai)
                kq["doan"] = d
            except Exception as e:
                kq["loi"] = e
        th = threading.Thread(target=chay, daemon=True)
        th.start()
        while th.is_alive():
            time.sleep(1)
            yield None, str(tm), str(nk)
        if "loi" in kq:
            raise kq["loi"]
        doan = kq["doan"]
        (tm / "doan.json").write_text(json.dumps(doan, ensure_ascii=False, indent=1), encoding="utf-8")
        df = bang_dich_df(doan)
        nk("XONG bước 1. Sửa bản dịch trong bảng nếu cần, rồi bấm Bước 2.")
        yield df, str(tm), str(nk)
    except Exception as e:
        nk(f"LỖI: {e}")
        yield None, str(tm), str(nk)


def dich_lai(df, tm, model, phong_cach, tu_bt=True, may_ai="ollama"):
    """Dich lai tu cot Goc (sau khi ban sua chu Trung nghe nham)."""
    nk = Nhat()
    if df is None or not tm:
        yield df, "Làm Bước 1 trước."
        return
    doan = []
    for _, r in pd.DataFrame(df, columns=COT).iterrows():
        try:
            doan.append({"bd": float(r["Bắt đầu"]), "kt": float(r["Kết thúc"]), "goc": str(r["Gốc"] or ""), "viet": ""})
        except (TypeError, ValueError):
            continue
    nk(f"Dịch lại {len(doan)} câu...")
    yield gr.update(), str(nk)
    try:
        X.dich(doan, model.strip(), phong_cach, nk, tu_bien_tap=tu_bt, may_ai=may_ai)
        (Path(tm) / "doan.json").write_text(json.dumps(doan, ensure_ascii=False, indent=1), encoding="utf-8")
        nk("XONG dịch lại.")
        yield bang_dich_df(doan), str(nk)
    except Exception as e:
        nk(f"LỖI: {e}")
        yield gr.update(), str(nk)


def buoc2(df, tm, che_do, giong, tieng_goc, muc_nen, toc_max, gan_cung, song_ngu, che_goc=True,
          kieu_che="khung", do_dam=100, co_chu=100, mau_khung="trang", tren=62, duoi=98, can_sub=True,
          tao_rm=True):
    nk = Nhat()
    if df is None or not tm:
        yield None, None, "Làm Bước 1 trước."
        return
    tm = Path(tm)
    video = next(tm.glob("goc.*"))
    doan = []
    for _, r in pd.DataFrame(df, columns=COT).iterrows():
        try:
            bd, kt = float(r["Bắt đầu"]), float(r["Kết thúc"])
        except (TypeError, ValueError):
            continue
        viet = str(r["Tiếng Việt"] or "").strip()
        if viet and kt > bd:
            doan.append({"bd": bd, "kt": kt, "goc": str(r["Gốc"] or ""), "viet": viet})
    if not doan:
        yield None, None, "Bảng trống."
        return
    try:
        info = X.thong_tin_video(video)
        doc = info["h"] > info["w"]
        # Moc thoi gian: lay phu de Trung tren hinh lam chuan (quet truoc khi doc thuyet minh)
        vung = None
        if (che_goc or can_sub) and not (tm / "vung_sub.json").exists() and not (tm / "khong_co_sub").exists():
            nk("Quét phụ đề Trung trên hình (vị trí + mốc thời gian)...")
            yield None, None, str(nk)
            try:
                X.doc_phu_de(video, tm, "zh", tren / 100, duoi / 100, fps=3, cb=nk)
            except Exception as e:
                nk(f"  Không quét được phụ đề cứng: {e}")
            if not (tm / "vung_sub.json").exists():
                (tm / "khong_co_sub").write_text("", encoding="utf-8")  # lan sau khong quet lai
                nk("  Video không có phụ đề cứng -> giữ mốc thời gian theo giọng nói.")
        if (tm / "vung_sub.json").exists():
            vung = json.loads((tm / "vung_sub.json").read_text(encoding="utf-8"))
        if can_sub and vung and vung.get("cau"):
            doan = X.can_theo_phu_de(doan, vung["cau"], nk)
            (tm / "doan_can.json").write_text(json.dumps(doan, ensure_ascii=False, indent=1), encoding="utf-8")
        if not che_goc:
            vung = None
        srt = tm / "vietsub.srt"
        X.ghi_srt(doan, srt, "viet", 28 if doc else 42, song_ngu=song_ngu)
        nk(f"Đã xuất phụ đề {len(doan)} câu.")
        yield None, str(srt), str(nk)

        co_tm = che_do in ("Thuyết minh", "Thuyết minh + Vietsub")
        co_sub = che_do in ("Vietsub", "Thuyết minh + Vietsub")

        # am nen
        X.tach_am(video, tm / "am48k.wav", X.SR_RA, 2)
        nen_p = tm / "am48k.wav"
        if tieng_goc == "Tách lời gốc, giữ nhạc nền":
            nk("Tách lời gốc (Demucs, 1-3 phút)...")
            yield None, str(srt), str(nk)
            p = X.tach_loi(nen_p, tm, nk)
            nen_p = p or nen_p
            muc = muc_nen if p else min(muc_nen, -14)
        elif tieng_goc == "Giảm nhỏ tiếng gốc":
            muc = muc_nen
        elif tieng_goc == "Tắt tiếng gốc":
            muc = -120
        else:
            muc = 0
        nen, sr = X.doc_wav(nen_p)
        if nen.shape[1] == 1:
            nen = np.repeat(nen, 2, axis=1)

        giong_am = None
        if co_tm:
            if not giong:
                raise RuntimeError("Chưa chọn giọng (bỏ file vào Documents\\VoiceAI-Local\\giong_mau).")
            nk("Đọc thuyết minh bằng giọng clone (VieNeu)...")
            yield None, str(srt), str(nk)
            giong_am = X.thuyet_minh(doan, X.VOICE / "giong_mau" / giong, info["dai"], toc_max, tm, nk,
                                     luu_cau=tm / "rm_thuyet_minh" if tao_rm else None)
        muc_that = muc if co_tm else (0 if tieng_goc == "Giữ nguyên" else muc)
        am = X.tron(giong_am, nen, muc_that)
        X.ghi_wav(tm / "am_cuoi.wav", am, X.SR_RA)

        ra = tm / f"KET_QUA_{che_do.replace(' + ', '_').replace(' ', '_')}.mp4"
        nk("Xuất video...")
        yield None, str(srt), str(nk)
        X.xuat_video(video, tm / "am_cuoi.wav", srt if (co_sub and gan_cung) else None, ra, info, nk, vung=vung,
                     doan=doan, kieu_che=kieu_che, do_dam=do_dam / 100, co_chu=co_chu / 100, mau=mau_khung)
        nk(f"XONG: {ra}")
        if tao_rm:
            try:
                R.tao_ban_dung(tm, info, doan, vung, nen_p, muc_that, co_sub, co_tm, kieu_che, do_dam / 100,
                               co_chu / 100, mau_khung, nk)
                nk("-> Muốn xem/sửa từng câu: bấm 'Mở trình chỉnh sửa Remotion' ở Bước 3.")
            except Exception as e:
                nk(f"  (Không tạo được bản chỉnh sửa Remotion: {e})")
        yield str(ra), str(srt), str(nk)
    except Exception as e:
        nk(f"LỖI: {e}")
        yield None, None, str(nk)


def _ma_rm(tm):
    if not tm or not (Path(tm) / "remotion_ma.txt").exists():
        raise RuntimeError("Chưa có bản chỉnh sửa: chạy Bước 2 (tích 'Tạo bản chỉnh sửa Remotion') trước.")
    return (Path(tm) / "remotion_ma.txt").read_text(encoding="utf-8").strip()


def mo_rm(tm):
    nk = Nhat()
    try:
        url = R.mo_studio(_ma_rm(tm), nk)
        nk(f"Đã mở trình chỉnh sửa: {url}")
        nk("Bấm vào từng câu trên dòng thời gian để sửa chữ, vị trí khung, cỡ chữ, màu, thời gian;"
           " kéo/cắt từng câu thuyết minh. Sửa xong quay lại đây bấm 'Xuất nhanh từ bản đã chỉnh'.")
    except Exception as e:
        nk(f"LỖI: {e}")
    return str(nk)


def xuat_rm_nhanh(tm):
    yield from xuat_rm(tm, nhanh=True)


def xuat_rm(tm, nhanh=False):
    nk = Nhat()
    try:
        ma = _ma_rm(tm)
        ra = Path(tm) / f"KET_QUA_DA_CHINH_{datetime.now():%H%M%S}.mp4"
        if nhanh:
            nk("Xuất nhanh từ bản đã chỉnh (đọc chỉnh sửa trong Remotion, xuất bằng card đồ họa)...")
        else:
            nk("Xuất bằng Remotion (chậm; lần đầu tải trình duyệt dựng hình ~100MB)...")
        yield None, str(nk)
        import threading
        loi = []
        viec = (lambda: R.xuat_nhanh(ma, Path(tm), ra, nk)) if nhanh else (lambda: R.xuat(ma, ra, nk))
        t = threading.Thread(target=lambda: _chay_bat_loi(viec, loi), daemon=True)
        t.start()
        while t.is_alive():
            time.sleep(1.5)
            yield None, str(nk)
        if loi:
            raise loi[0]
        nk(f"XONG: {ra}")
        yield str(ra), str(nk)
    except Exception as e:
        nk(f"LỖI: {e}")
        yield None, str(nk)


def _chay_bat_loi(f, loi):
    try:
        f()
    except Exception as e:  # chuyen loi ve luong giao dien
        loi.append(e)


def mo_thu_muc(tm):
    if tm and Path(tm).exists():
        subprocess.Popen(["explorer", str(Path(tm))]) if sys.platform == "win32" else None

# ---------------------------------------------------------------- giao dien

with gr.Blocks(title="Studio Việt") as app:
    gr.Markdown("# Studio Việt\nSăn đề tài hot · Thuyết minh & Vietsub bằng giọng clone của bạn — chạy 100% trên máy.")
    with gr.Tab("1 · Săn đề tài hot"):
        with gr.Row():
            cd = gr.Dropdown(["Tất cả"] + list(json.loads((SAN / "cau_hinh.json").read_text(encoding="utf-8-sig"))["chu_de"])
                             if (SAN / "cau_hinh.json").exists() else ["Tất cả"], value="Tất cả", label="Chủ đề")
            b_quet = gr.Button("Quét ngay", variant="primary")
            b_html = gr.Button("Mở bảng đầy đủ (trình duyệt)")
        tt_san = gr.Textbox(label="Trạng thái", lines=2)
        bang = gr.Dataframe(wrap=True, interactive=False)
        b_quet.click(quet, cd, [bang, tt_san])
        cd.change(doc_bang, cd, [bang, tt_san])
        b_html.click(mo_html)
        app.load(doc_bang, cd, [bang, tt_san])

    with gr.Tab("2 · Thuyết minh & Vietsub"):
        gr.Markdown("Dùng cho video **bạn có quyền sử dụng** (của bạn, đã xin phép/mua bản quyền, hoặc giấy phép cho dùng lại).")
        tm_state = gr.State("")
        with gr.Row():
            with gr.Column():
                f_vid = gr.File(label="File video trên máy", file_types=["video"])
                with gr.Row():
                    nn = gr.Dropdown([("Tiếng Trung", "zh"), ("Tiếng Anh", "en"), ("Tiếng Nhật", "ja"),
                                      ("Tiếng Hàn", "ko"), ("Tự nhận", "auto")], value="zh", label="Ngôn ngữ chính")
                    nn_phu = gr.Dropdown([("Tiếng Nhật", "ja"), ("Tiếng Hàn", "ko"), ("Tiếng Anh", "en"),
                                          ("Tiếng Trung", "zh"), ("Tiếng Quảng Đông", "yue"), ("Tiếng Thái", "th")],
                                         value=[], multiselect=True,
                                         label="Ngôn ngữ phụ (để trống nếu video chỉ 1 thứ tiếng)")
                    pc = gr.Dropdown(["kể chuyện cuốn hút, giàu cảm xúc", "trẻ trung, gần gũi như nói chuyện",
                                      "trang trọng như bản tin", "hài hước, dí dỏm"],
                                     value="kể chuyện cuốn hút, giàu cảm xúc", label="Giọng văn dịch", allow_custom_value=True)
                co_sub = gr.Checkbox(False, label="Video có phụ đề cứng (đọc chữ trên hình thay vì nghe giọng)")
                with gr.Group(visible=False) as nhom_sub:
                    nn_sub = gr.Dropdown([("Tiếng Trung (giản thể / phồn thể)", "zh"), ("Tiếng Anh", "en")],
                                         value="zh", label="Ngôn ngữ của phụ đề trên hình")
                    with gr.Row():
                        tren = gr.Slider(30, 95, value=62, step=1, label="Vùng phụ đề: từ (% chiều cao, tính từ trên)")
                        duoi = gr.Slider(40, 100, value=98, step=1, label="đến (%)")
                    nghe_them = gr.Checkbox(True, label="Nghe thêm giọng ở các đoạn KHÔNG có phụ đề (video có đoạn thiếu sub)")
                    fps_sub = gr.Slider(1, 5, value=3, step=1,
                                        label="Số khung đọc mỗi giây (ít = nhanh hơn; 2–3 là đủ cho phụ đề Douyin)")
                co_sub.change(lambda v: gr.update(visible=v), co_sub, nhom_sub)
                mdl = gr.Textbox(CH.get("model_ollama", "qwen3:8b, qwen3:4b"), label="Model dịch (Ollama) — dùng model đầu tiên có sẵn")
                with gr.Row():
                    ai = gr.Dropdown(MAY_AI, value="claudecode:sonnet" if X.claude_code_exe() else ("claude-sonnet-5-5" if X.khoa_claude() else "ollama"),
                                     label="AI dịch & biên tập")
                    khoa = gr.Textbox(type="password", label="Khóa API Claude (chỉ cần nếu chọn bản API)",
                                      placeholder="sk-ant-... (đã lưu)" if X.khoa_claude() else "sk-ant-...")
                    b_khoa = gr.Button("Lưu khóa", scale=0)
                with gr.Row():
                    khoa_dl = gr.Textbox(type="password", label="Khóa API DeepL (chỉ cần nếu chọn DeepL)",
                                         placeholder="...:fx (đã lưu)" if X.khoa_deepl() else "khóa gói Free có đuôi :fx")
                    b_khoa_dl = gr.Button("Lưu khóa DeepL", scale=0)
                tt_khoa = gr.Markdown("")
                tu_bt = gr.Checkbox(True, label="Biên tập tự động (AI soát và tự sửa từng câu, đánh dấu ⚠ câu cần bạn xem)")
                b1 = gr.Button("Bước 1 · Nhận dạng, dịch & biên tập", variant="primary")
            with gr.Column():
                log1 = gr.Textbox(label="Tiến trình", lines=12)
        bang_dich = gr.Dataframe(headers=COT, datatype=["number", "number", "str", "str", "str"],
                                 interactive=True, wrap=True, label="Bản dịch (sửa trực tiếp được)")
        b_dl = gr.Button("↻ Dịch lại từ cột Gốc (sau khi sửa chữ Trung nghe nhầm)")
        with gr.Row():
            che_do = gr.Radio(["Vietsub", "Thuyết minh", "Thuyết minh + Vietsub"],
                              value="Thuyết minh + Vietsub", label="Chế độ")
            gi = gr.Dropdown(ds_giong(), value=(ds_giong() or [None])[0], label="Giọng thuyết minh (VoiceAI-Local)")
            b_lm = gr.Button("↻", scale=0)
        with gr.Row():
            tg = gr.Radio(["Tách lời gốc, giữ nhạc nền", "Giảm nhỏ tiếng gốc", "Tắt tiếng gốc", "Giữ nguyên"],
                          value="Tách lời gốc, giữ nhạc nền", label="Tiếng gốc")
            mn = gr.Slider(-30, 0, value=-8, step=1, label="Âm lượng nền (dB)")
            tmx = gr.Slider(1.0, 1.5, value=1.3, step=0.05, label="Tăng tốc tối đa khi câu dài")
        with gr.Row():
            gc_ = gr.Checkbox(True, label="Gắn cứng phụ đề vào video")
            sn = gr.Checkbox(False, label="Phụ đề song ngữ (Việt + gốc)")
            che = gr.Checkbox(True, label="Che phụ đề Trung trên hình, đặt Vietsub đè đúng chỗ (tự quét vị trí nếu Bước 1 dùng nghe giọng)")
            can_sub = gr.Checkbox(True, label="Căn Vietsub và giọng đọc theo phụ đề Trung trên hình (đổi câu đúng lúc sub Trung đổi)")
        with gr.Row():
            kieu_che = gr.Radio([("Khung nền (khuyên dùng)", "khung"), ("Làm mờ + khung nhạt", "mo")],
                                value="khung", label="Kiểu che phụ đề gốc")
            mau_khung = gr.Radio([("Trắng đục, chữ đen", "trang"), ("Đen, chữ trắng", "den")],
                                 value="trang", label="Màu khung nền")
            do_dam = gr.Slider(50, 100, value=100, step=5, label="Độ đậm khung nền (%)")
            co_chu = gr.Slider(60, 140, value=100, step=5, label="Cỡ chữ Vietsub (%)")
        tao_rm = gr.Checkbox(True, label="Tạo bản chỉnh sửa Remotion (xem lại & sửa từng câu sau khi xong)")
        b2 = gr.Button("Bước 2 · Tạo video", variant="primary")
        with gr.Row():
            v_ra = gr.Video(label="Kết quả")
            with gr.Column():
                f_srt = gr.File(label="Phụ đề .srt")
                log2 = gr.Textbox(label="Tiến trình", lines=10)
                b_tm = gr.Button("Mở thư mục dự án")
        gr.Markdown("### Bước 3 · Xem lại & chỉnh sửa (Remotion) — tùy chọn\n"
                    "Mở bản dựng trong Remotion Studio: mỗi câu Vietsub và mỗi câu thuyết minh là một khối riêng trên "
                    "dòng thời gian. Sửa chữ, kéo vị trí/kích thước khung che, cỡ chữ, màu, dời/cắt thời gian, chỉnh âm "
                    "lượng. Chỉnh sửa tự lưu. Xong thì bấm Xuất.")
        with gr.Row():
            b_rm = gr.Button("Mở trình chỉnh sửa Remotion")
            b_rmn = gr.Button("Xuất nhanh từ bản đã chỉnh (card đồ họa)", variant="primary")
            b_rmx = gr.Button("Xuất bằng Remotion (chậm, giống hệt bản xem)")
        with gr.Row():
            v_rm = gr.Video(label="Video đã chỉnh")
            log3 = gr.Textbox(label="Tiến trình Bước 3", lines=8)
        b1.click(buoc1, [f_vid, nn, mdl, pc, tu_bt, ai, nn_phu, co_sub, nn_sub, tren, duoi, fps_sub, nghe_them], [bang_dich, tm_state, log1])
        b_khoa.click(luu_khoa, khoa, tt_khoa)
        b_khoa_dl.click(luu_khoa_deepl, khoa_dl, tt_khoa)
        b_dl.click(dich_lai, [bang_dich, tm_state, mdl, pc, tu_bt, ai], [bang_dich, log1])
        b2.click(buoc2, [bang_dich, tm_state, che_do, gi, tg, mn, tmx, gc_, sn, che, kieu_che, do_dam, co_chu, mau_khung, tren, duoi, can_sub, tao_rm], [v_ra, f_srt, log2])
        b_rm.click(mo_rm, tm_state, log3)
        b_rmn.click(xuat_rm_nhanh, tm_state, [v_rm, log3])
        b_rmx.click(xuat_rm, tm_state, [v_rm, log3])
        b_lm.click(lambda: gr.update(choices=ds_giong()), None, gi)
        b_tm.click(mo_thu_muc, tm_state)

if __name__ == "__main__":
    DU_AN.mkdir(exist_ok=True)
    import os
    kw = dict(server_name="127.0.0.1", server_port=7861, inbrowser=not os.environ.get("STUDIO_NO_BROWSER"))
    try:
        app.queue().launch(theme=gr.themes.Soft(), **kw)
    except TypeError:
        app.queue().launch(**kw)
