# -*- coding: utf-8 -*-
"""
SAN DE TAI HOT TU MANG XA HOI TRUNG QUOC (chay local)
- Lay bang xep hang hot cong khai (tieu de + do hot + link) qua DailyHotApi (MIT)
- KHONG tai video/bai viet: chi lay de tai de ban tu lam noi dung rieng
- Dich tieu de sang tieng Viet bang model offline Helsinki-NLP/opus-mt-zh-vi
- Loc theo chu de (cau_hinh.json), theo doi lich su: de tai MOI, TANG HANG, BEN VUNG
- Xuat: ket_qua/de_tai_<ngay_gio>.xlsx + ket_qua/bang_de_tai.html (tu mo trinh duyet)
"""
import html
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

import requests

GOC = Path(__file__).resolve().parent
API_DIR = GOC / "DailyHotApi"
KQ = GOC / "ket_qua"
DB = GOC / "lich_su.db"


def cau_hinh() -> dict:
    return json.loads((GOC / "cau_hinh.json").read_text(encoding="utf-8-sig"))

# ------------------------------------------------------------ server DailyHotApi

def cong_mo(cong: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", cong)) == 0


def bat_api(cong: int):
    if cong_mo(cong):
        return None
    if not (API_DIR / "package.json").exists():
        sys.exit("[LOI] Chua cai DailyHotApi. Chay 1_CaiDat.bat truoc.")
    print("Khoi dong may chu bang hot (DailyHotApi)...")
    env = dict(os.environ, PORT=str(cong))
    p = subprocess.Popen("npm run start", cwd=API_DIR, shell=True, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if cong_mo(cong):
            time.sleep(1)
            return p
        time.sleep(1)
    tat_api(p)
    sys.exit("[LOI] May chu khong khoi dong duoc. Chay 2_ChayApiRieng.bat de xem loi.")


def tat_api(p):
    if p is None:
        return
    if os.name == "nt":
        subprocess.run(f"taskkill /T /F /PID {p.pid}", shell=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        p.terminate()


def lay_bang(cong: int, route: str) -> list[dict]:
    try:
        r = requests.get(f"http://127.0.0.1:{cong}/{route}", timeout=30)
        r.raise_for_status()
        return [x for x in r.json().get("data", []) if x.get("title")]
    except Exception as e:
        print(f"  ! {route}: {e}")
        return []

# ------------------------------------------------------------ dich

class BoDich:
    def __init__(self, db: sqlite3.Connection, bat: bool):
        self.db, self.model = db, None
        db.execute("CREATE TABLE IF NOT EXISTS dich (zh TEXT PRIMARY KEY, vi TEXT)")
        if not bat:
            return
        try:
            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            print("Nap model dich Trung -> Viet (lan dau tai ~300MB)...")
            ten = "Helsinki-NLP/opus-mt-zh-vi"
            self.tok = AutoTokenizer.from_pretrained(ten)
            self.model = AutoModelForSeq2SeqLM.from_pretrained(ten).eval()
            self.torch = torch
        except Exception as e:
            print(f"  (Khong nap duoc model dich, bo qua dich: {e})")

    def dich(self, ds: list[str]) -> dict[str, str]:
        kq = dict(self.db.execute(
            f"SELECT zh, vi FROM dich WHERE zh IN ({','.join('?' * len(ds))})", ds).fetchall()) if ds else {}
        can = [t for t in dict.fromkeys(ds) if t not in kq]
        if can and self.model is not None:
            print(f"Dich {len(can)} tieu de moi...")
            for i in range(0, len(can), 16):
                lo = can[i:i + 16]
                with self.torch.no_grad():
                    vao = self.tok(lo, return_tensors="pt", padding=True, truncation=True, max_length=128)
                    ra = self.model.generate(**vao, max_new_tokens=128, num_beams=4)
                for zh, vi in zip(lo, self.tok.batch_decode(ra, skip_special_tokens=True)):
                    kq[zh] = vi.strip()
                    self.db.execute("INSERT OR REPLACE INTO dich VALUES (?, ?)", (zh, kq[zh]))
            self.db.commit()
        return kq

# ------------------------------------------------------------ xu ly

def khop_chu_de(zh: str, vi: str, chu_de: dict) -> list[str]:
    zh_l, vi_l = zh.lower(), vi.lower()
    return [ten for ten, tu in chu_de.items() if any(t.lower() in zh_l or t.lower() in vi_l for t in tu)]


def cap_nhat_lich_su(db, nguon: str, tieu_de: str, hang: int, hot, bay_gio: str) -> dict:
    db.execute("""CREATE TABLE IF NOT EXISTS lich_su (nguon TEXT, tieu_de TEXT, lan_dau TEXT, lan_cuoi TEXT,
                  so_lan INT, hang_tot INT, hang_truoc INT, PRIMARY KEY (nguon, tieu_de))""")
    cu = db.execute("SELECT lan_dau, so_lan, hang_tot, hang_truoc FROM lich_su WHERE nguon=? AND tieu_de=?",
                    (nguon, tieu_de)).fetchone()
    if cu is None:
        db.execute("INSERT INTO lich_su VALUES (?,?,?,?,?,?,?)", (nguon, tieu_de, bay_gio, bay_gio, 1, hang, hang))
        return {"moi": True, "doi_hang": 0, "so_lan": 1, "lan_dau": bay_gio}
    lan_dau, so_lan, hang_tot, hang_truoc = cu
    db.execute("UPDATE lich_su SET lan_cuoi=?, so_lan=?, hang_tot=?, hang_truoc=? WHERE nguon=? AND tieu_de=?",
               (bay_gio, so_lan + 1, min(hang_tot, hang), hang, nguon, tieu_de))
    return {"moi": False, "doi_hang": hang_truoc - hang, "so_lan": so_lan + 1, "lan_dau": lan_dau}


def diem(muc: dict, tong: int) -> float:
    d = 100 * (1 - (muc["hang"] - 1) / max(tong, 1))   # thu hang trong bang
    d += 25 if muc["moi"] else 0                        # vua xuat hien
    d += min(max(muc["doi_hang"], 0), 20)               # dang leo hang
    d += min(muc["so_lan"], 10) * 2                     # ben vung qua nhieu lan quet
    d += 15 * len(muc["chu_de"])                        # dung ngach cua ban
    return round(d, 1)

# ------------------------------------------------------------ xuat

def xuat_excel(ds: list[dict], chu_de: dict, duong_dan: Path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    cot = ["Điểm", "Nền tảng", "Hạng", "Tiêu đề (Việt)", "Tiêu đề gốc", "Chủ đề", "Độ hot",
           "Mới", "Đổi hạng", "Số lần thấy", "Thấy lần đầu", "Link"]
    wb = Workbook()
    wb.remove(wb.active)

    def sheet(ten, hang):
        ws = wb.create_sheet(ten[:31])
        ws.append(cot)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="C0392B")
        for m in hang:
            ws.append([m["diem"], m["nen_tang"], m["hang"], m["vi"], m["zh"], ", ".join(m["chu_de"]),
                       m["hot"], "MỚI" if m["moi"] else "", m["doi_hang"] or "", m["so_lan"], m["lan_dau"], m["url"]])
            if m["url"]:
                o = ws.cell(ws.max_row, 12)
                o.hyperlink, o.font = m["url"], Font(color="0563C1", underline="single")
        for i, w in enumerate([7, 12, 6, 55, 40, 26, 12, 6, 9, 10, 17, 40], 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    sheet("Tất cả", ds)
    for ten in chu_de:
        hang = [m for m in ds if ten in m["chu_de"]]
        if hang:
            sheet(ten.replace("/", "-"), hang)
    wb.save(duong_dan)


def xuat_html(ds: list[dict], chu_de: dict, nguon: dict, duong_dan: Path, luc: str):
    e = html.escape
    dong = []
    for m in ds:
        nhan = "".join(f'<span class="tag">{e(c)}</span>' for c in m["chu_de"])
        moi = '<span class="moi">MỚI</span>' if m["moi"] else ""
        len_ = f'<span class="len">▲{m["doi_hang"]}</span>' if m["doi_hang"] > 0 else ""
        dong.append(
            f'<tr data-nt="{e(m["nen_tang"])}" data-cd="{e("|".join(m["chu_de"]))}">'
            f'<td class="d">{m["diem"]}</td><td>{e(m["nen_tang"])}<br><small>#{m["hang"]}</small></td>'
            f'<td><b>{e(m["vi"] or m["zh"])}</b> {moi}{len_}<br><small>{e(m["zh"])}</small><br>{nhan}</td>'
            f'<td>{e(str(m["hot"] or ""))}</td><td>{m["so_lan"]}</td>'
            f'<td><a href="{e(m["url"])}" target="_blank" rel="noopener">Mở</a></td></tr>')
    chon_nt = "".join(f'<option>{e(v)}</option>' for v in sorted({m["nen_tang"] for m in ds}))
    chon_cd = "".join(f'<option>{e(c)}</option>' for c in chu_de)
    duong_dan.write_text(f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">
<title>Đề tài hot Trung Quốc</title><style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:0;background:#f6f5f2;color:#222}}
header{{background:#1f2937;color:#fff;padding:14px 20px}}h1{{margin:0;font-size:20px}}
.bar{{display:flex;gap:10px;padding:12px 20px;flex-wrap:wrap;position:sticky;top:0;background:#f6f5f2;border-bottom:1px solid #ddd}}
input,select{{padding:8px;border:1px solid #ccc;border-radius:6px;font-size:14px}}input{{flex:1;min-width:220px}}
table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{padding:8px 10px;border-bottom:1px solid #eee;vertical-align:top;text-align:left;font-size:14px}}
th{{background:#fafafa;position:sticky;top:58px}}td.d{{font-weight:700;color:#c0392b}}small{{color:#777}}
.tag{{display:inline-block;background:#e8f0fe;color:#1a56db;border-radius:10px;padding:1px 8px;margin:3px 4px 0 0;font-size:12px}}
.moi{{background:#c0392b;color:#fff;border-radius:4px;padding:0 5px;font-size:11px}}.len{{color:#15803d;font-size:12px;margin-left:4px}}
a{{color:#1a56db}}</style></head><body>
<header><h1>Đề tài hot từ mạng xã hội Trung Quốc</h1><small>Quét lúc {e(luc)} · {len(ds)} đề tài · chỉ dùng làm ý tưởng, hãy tự làm nội dung của bạn</small></header>
<div class="bar"><input id="q" placeholder="Tìm (tiếng Việt hoặc tiếng Trung)..."><select id="nt"><option value="">Mọi nền tảng</option>{chon_nt}</select>
<select id="cd"><option value="">Mọi chủ đề</option><option value="__co">Chỉ đề tài thuộc ngách của tôi</option>{chon_cd}</select>
<label><input type="checkbox" id="moi"> Chỉ đề tài mới</label></div>
<table><thead><tr><th>Điểm</th><th>Nền tảng</th><th>Đề tài</th><th>Độ hot</th><th>Số lần thấy</th><th>Nguồn</th></tr></thead><tbody>
{''.join(dong)}</tbody></table>
<script>
const q=document.getElementById('q'),nt=document.getElementById('nt'),cd=document.getElementById('cd'),moi=document.getElementById('moi');
function loc(){{const s=q.value.toLowerCase();for(const r of document.querySelectorAll('tbody tr')){{
const c=r.dataset.cd;let ok=(!s||r.textContent.toLowerCase().includes(s))&&(!nt.value||r.dataset.nt===nt.value)
&&(!cd.value||(cd.value==='__co'?c!=='':c.split('|').includes(cd.value)))&&(!moi.checked||r.querySelector('.moi'));
r.style.display=ok?'':'none';}}}}
[q,nt,cd,moi].forEach(x=>x.addEventListener('input',loc));
</script></body></html>""", encoding="utf-8")

# ------------------------------------------------------------ chinh

def main() -> int:
    ch = cau_hinh()
    cong, nguon, chu_de = ch.get("cong_api", 6688), ch["nguon"], ch["chu_de"]
    KQ.mkdir(exist_ok=True)
    db = sqlite3.connect(DB)
    luc = datetime.now().strftime("%Y-%m-%d %H:%M")

    p = bat_api(cong)
    tho = []
    try:
        for route, ten in nguon.items():
            bang = lay_bang(cong, route)
            print(f"  {ten:12s} {len(bang)} muc")
            for i, x in enumerate(bang, 1):
                tho.append({"nen_tang": ten, "hang": i, "tong": len(bang), "zh": x["title"].strip(),
                            "hot": x.get("hot"), "url": x.get("url") or x.get("mobileUrl") or ""})
    finally:
        tat_api(p)

    if not tho:
        print("[LOI] Khong lay duoc du lieu nao. Kiem tra mang.")
        return 1

    vi = BoDich(db, ch.get("dich_tieng_viet", True)).dich([m["zh"] for m in tho])
    ds = []
    for m in tho:
        m["vi"] = vi.get(m["zh"], "")
        m["chu_de"] = khop_chu_de(m["zh"], m["vi"], chu_de)
        m.update(cap_nhat_lich_su(db, m["nen_tang"], m["zh"], m["hang"], m["hot"], luc))
        m["diem"] = diem(m, m["tong"])
        if m["chu_de"] or not ch.get("chi_hien_chu_de"):
            ds.append(m)
    db.commit()
    ds.sort(key=lambda m: -m["diem"])

    ten_file = KQ / f"de_tai_{datetime.now():%Y%m%d_%H%M}.xlsx"
    xuat_excel(ds, chu_de, ten_file)
    trang = KQ / "bang_de_tai.html"
    xuat_html(ds, chu_de, nguon, trang, luc)
    (KQ / "de_tai_moi.json").write_text(json.dumps(
        {"luc": luc, "chu_de": list(chu_de), "ds": [{k: m[k] for k in ("diem", "nen_tang", "hang", "vi", "zh", "chu_de",
         "hot", "moi", "doi_hang", "so_lan", "lan_dau", "url")} for m in ds]}, ensure_ascii=False, default=str),
        encoding="utf-8")
    so_ngach = sum(1 for m in ds if m["chu_de"])
    print(f"\nXONG: {len(ds)} de tai ({so_ngach} thuoc ngach cua ban, {sum(m['moi'] for m in ds)} moi)")
    print(f"  Excel: {ten_file}\n  Bang:  {trang}")
    if "--khong-mo" not in sys.argv:
        webbrowser.open(trang.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
