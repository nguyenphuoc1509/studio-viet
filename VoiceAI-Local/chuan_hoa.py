# -*- coding: utf-8 -*-
"""
Chuan hoa van ban tieng Viet truoc khi dua vao TTS:
so -> chu, %, ngay thang, gio, tien te, don vi, viet tat (tu_dien.txt).
Giup may doc dung va tron tru hon, khong vap o so lieu.
"""
import re
from pathlib import Path

CHU_SO = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _ba_so(n: int, day_du: bool) -> str:
    """Doc nhom 3 chu so (0-999). day_du=True: doc ca 'khong tram', 'linh'."""
    tram, chuc, dv = n // 100, (n // 10) % 10, n % 10
    w = []
    if day_du or tram:
        w += [CHU_SO[tram], "trăm"]
    if chuc == 0:
        if dv:
            if w:
                w.append("linh")
            w.append(CHU_SO[dv])
    elif chuc == 1:
        w.append("mười")
        if dv:
            w.append("lăm" if dv == 5 else CHU_SO[dv])
    else:
        w += [CHU_SO[chuc], "mươi"]
        if dv == 1:
            w.append("mốt")
        elif dv == 4:
            w.append("tư")
        elif dv == 5:
            w.append("lăm")
        elif dv:
            w.append(CHU_SO[dv])
    return " ".join(w)


def doc_so(n: int) -> str:
    if n == 0:
        return "không"
    if n < 0:
        return "âm " + doc_so(-n)
    if n >= 10**12:  # qua lon -> doc tung chu so
        return " ".join(CHU_SO[int(c)] for c in str(n))
    nhom = []
    for ten, gt in (("tỷ", 10**9), ("triệu", 10**6), ("nghìn", 10**3), ("", 1)):
        nhom.append(((n // gt) % 1000, ten))
    w, da_bat_dau = [], False
    for so, ten in nhom:
        if so == 0:
            continue
        w.append(_ba_so(so, day_du=da_bat_dau))
        if ten:
            w.append(ten)
        da_bat_dau = True
    return " ".join(w)


def doc_so_chuoi(s: str) -> str:
    """'1.000.000' -> mot trieu; '3,5' / '3.5' -> ba phay nam; '007' -> khong khong bay."""
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):  # dau cham ngan cach hang nghin
        return doc_so(int(s.replace(".", "")))
    m = re.fullmatch(r"(\d+)[,.](\d+)", s)
    if m:
        nguyen, le = m.groups()
        le_doc = doc_so(int(le)) if not le.startswith("0") else " ".join(CHU_SO[int(c)] for c in le)
        return f"{doc_so(int(nguyen))} phẩy {le_doc}"
    if len(s) > 1 and s.startswith("0"):  # so dien thoai, ma so
        return " ".join(CHU_SO[int(c)] for c in s)
    return doc_so(int(s))


SO = r"\d+(?:[.,]\d+)*"

DON_VI = [
    (r"km/h", "ki lô mét trên giờ"), (r"km²|km2", "ki lô mét vuông"), (r"m²|m2", "mét vuông"),
    (r"m³|m3", "mét khối"), (r"km", "ki lô mét"), (r"cm", "xen ti mét"), (r"mm", "mi li mét"),
    (r"kg", "ki lô gam"), (r"mg", "mi li gam"), (r"ml", "mi li lít"), (r"°C|độ C", "độ xê"),
    (r"kWh", "ki lô oát giờ"), (r"kW", "ki lô oát"), (r"GB", "ghi ga bai"), (r"MB", "mê ga bai"),
    (r"tr", "triệu"), (r"k", "nghìn"), (r"đ|VNĐ|VND|đồng", "đồng"), (r"USD|\$", "đô la"),
    (r"m", "mét"), (r"g", "gam"), (r"l", "lít"), (r"h", "giờ"),
]


def nap_tu_dien(duong_dan: Path) -> list[tuple[str, str]]:
    ds = []
    if duong_dan.exists():
        for dong in duong_dan.read_text(encoding="utf-8-sig").splitlines():
            dong = dong.strip()
            if not dong or dong.startswith("#") or "=" not in dong:
                continue
            a, b = dong.split("=", 1)
            if a.strip():
                ds.append((a.strip(), b.strip()))
    ds.sort(key=lambda x: -len(x[0]))  # cum dai thay truoc
    return ds


def chuan_hoa(vb: str, tu_dien: list[tuple[str, str]] | None = None) -> str:
    # 1. Tu dien nguoi dung (khop nguyen tu, phan biet hoa thuong)
    for a, b in tu_dien or []:
        vb = re.sub(rf"(?<!\w){re.escape(a)}(?!\w)", b, vb)

    # 2. Ngay/thang/nam, gio
    vb = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b",
                lambda m: f"ngày {doc_so(int(m[1]))} tháng {_thang(int(m[2]))} năm {doc_so(int(m[3]))}", vb)
    vb = re.sub(r"\b(\d{1,2})/(\d{4})\b",
                lambda m: f"tháng {_thang(int(m[1]))} năm {doc_so(int(m[2]))}", vb)
    vb = re.sub(r"\b(\d{1,2})/(\d{1,2})\b",
                lambda m: f"ngày {doc_so(int(m[1]))} tháng {_thang(int(m[2]))}"
                if 1 <= int(m[1]) <= 31 and 1 <= int(m[2]) <= 12 else m[0], vb)
    vb = re.sub(r"\b(\d{1,2})[:hH](\d{2})\b",
                lambda m: f"{doc_so(int(m[1]))} giờ {doc_so(int(m[2]))} phút" if int(m[2]) else f"{doc_so(int(m[1]))} giờ", vb)

    # 3. Thu tu: thu 2 -> thu hai, thu 4 -> thu tu, thu 1 -> thu nhat
    vb = re.sub(r"\b([Tt]hứ) (\d)\b",
                lambda m: f"{m[1]} " + {"1": "nhất", "4": "tư"}.get(m[2], CHU_SO[int(m[2])]), vb)

    # 4. Khoang: 10-20 -> 10 đến 20
    vb = re.sub(rf"({SO})\s*[-–]\s*({SO})", r"\1 đến \2", vb)

    # 5. Tien te dung truoc: $100
    vb = re.sub(rf"\$\s*({SO})", lambda m: f"{doc_so_chuoi(m[1])} đô la", vb)

    # 6. Phan tram
    vb = re.sub(rf"({SO})\s*%", lambda m: f"{doc_so_chuoi(m[1])} phần trăm", vb)

    # 7. So + don vi
    for dv, doc in DON_VI:
        vb = re.sub(rf"({SO})\s*(?:{dv})(?![\wÀ-ỹ])", lambda m, d=doc: f"{doc_so_chuoi(m[1])} {d}", vb)

    # 8. So con lai
    vb = re.sub(SO, lambda m: doc_so_chuoi(m[0]), vb)

    # 9. Ky hieu
    vb = (vb.replace("&", " và ").replace("+", " cộng ").replace("=", " bằng ")
            .replace("…", "...").replace("“", "").replace("”", "").replace('"', "")
            .replace("(", ", ").replace(")", ", ").replace("[", "").replace("]", ""))
    vb = re.sub(r"\s*\.{3,}", ",", vb)          # dau ba cham -> nghi ngan
    vb = re.sub(r"\s+([,.!?;:])", r"\1", vb)
    vb = re.sub(r"([,.!?;:])\1+", r"\1", vb)
    vb = re.sub(r",\s*([.!?])", r"\1", vb)
    return re.sub(r"[ \t]+", " ", vb).strip()


def _thang(t: int) -> str:
    return "tư" if t == 4 else doc_so(t)


if __name__ == "__main__":
    for t in ["Năm 2026 có 1.250.000 người, tăng 15,5% so với 21/4/2025.",
              "Giá 105k, nhà 45m2, cách 3,2km. Gặp lúc 9h30 thứ 4.",
              "Tôi có $1500 và 2tr đồng; nhiệt độ 35°C, 10-20 người.", "Số 0901234567, mã 1005, 1000005."]:
        print(chuan_hoa(t))
