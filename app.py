import io
import os
import re
import json
import math
from dataclasses import dataclass, asdict, field
from datetime import date
from typing import List, Dict, Any, Optional, Tuple

import pandas as pd
import streamlit as st
from PIL import Image

try:
    import pdfplumber
except Exception:
    pdfplumber = None

try:
    import fitz  # PyMuPDF
except Exception:
    fitz = None

try:
    import pytesseract
    import numpy as np
    import cv2
except Exception:
    pytesseract = None
    np = None
    cv2 = None

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm, cm
    from reportlab.platypus import (
        SimpleDocTemplate, Table, TableStyle, Paragraph,
        Spacer, HRFlowable, KeepTogether
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    REPORTLAB_OK = True
except Exception:
    REPORTLAB_OK = False

# ── CONSTANTS ────────────────────────────────────────────────────────────────
VERSION = "Commercial v1.0"
COMPANY_NAME = "Mint Production"
COMPANY_TAGLINE = "Event Fabrication & Installation"
COMPANY_ADDRESS = "123 Workshop Road, Ho Chi Minh City"
COMPANY_PHONE = "+84 90 000 0000"
COMPANY_EMAIL = "quote@mintproduction.vn"
COMPANY_TAX = "0123456789"

DEFAULT_MARKUP = 0.20
DEFAULT_VAT = 0.10
DEFAULT_WASTE_FACTOR = 0.08
DEFAULT_LABOUR_RATE = 0.30   # % of material cost
DEFAULT_TRANSPORT_RATE = 0.05

UNIT_MAP = {
    "m2": "m²", "m²": "m²", "sqm": "m²",
    "m": "m", "ml": "m",
    "m3": "m³", "m³": "m³",
    "cái": "cái", "bộ": "bộ", "bộ ": "bộ",
    "cái ": "cái", "tấm": "tấm", "thanh": "thanh",
    "cuộn": "cuộn", "bình": "bình", "hộp": "hộp",
    "ls": "LS", "ls ": "LS", "lot": "LS",
}

EVENT_CATEGORIES = {
    "Backdrop": {
        "keywords": ["backdrop", "phông", "phong", "banner", "hiflex", "backwall"],
        "default_material": "Hiflex phủ bóng 540gsm",
        "default_unit": "m²",
        "sub_items": ["In ấn bề mặt", "Khung sắt hộp 25x25", "Chân đế ổn định", "Lắp đặt & tháo dỡ"],
    },
    "Booth / Gian hàng": {
        "keywords": ["booth", "gian hàng", "gian hang", "stand", "kiosk"],
        "default_material": "Gỗ MDF + Fomex",
        "default_unit": "m²",
        "sub_items": ["Vật liệu ốp mặt", "Khung xương", "In ấn đồ họa", "Điện nội thất cơ bản", "Lắp đặt & tháo dỡ"],
    },
    "Sân khấu": {
        "keywords": ["sân khấu", "san khau", "stage", "podium"],
        "default_material": "Sàn gỗ MDF 18mm + thảm phủ",
        "default_unit": "m²",
        "sub_items": ["Sàn bục bệ", "Cánh gà / màn sân khấu", "LED/Backdrops sân khấu", "Truss + âm thanh cơ bản", "Lắp đặt & tháo dỡ"],
    },
    "Truss / Kết cấu": {
        "keywords": ["truss", "kết cấu", "ket cau", "giàn giáo", "gian giao", "rigging"],
        "default_material": "Truss nhôm F34",
        "default_unit": "m",
        "sub_items": ["Thanh truss chính", "Chân đế + coupling", "Tời nâng (nếu cần)", "Lắp đặt & kiểm tra tải"],
    },
    "Vách ngăn": {
        "keywords": ["vách", "vach", "partition", "panel", "vách ngăn"],
        "default_material": "Tấm fomex 5mm + khung nhôm",
        "default_unit": "m²",
        "sub_items": ["Tấm vách", "Khung & kẹp", "In đồ họa (nếu có)", "Lắp đặt"],
    },
    "Bục bệ / Sàn nâng": {
        "keywords": ["bục", "buc", "bệ", "be", "riser", "platform", "sàn nâng", "san nang"],
        "default_material": "Gỗ MDF 18mm + thảm/Vinyl",
        "default_unit": "m²",
        "sub_items": ["Sàn bục", "Bề mặt phủ", "Cầu thang tiếp cận", "Lắp đặt & gia cường"],
    },
    "Logo / Signage": {
        "keywords": ["logo", "chữ nổi", "chu noi", "signage", "biển hiệu", "bien hieu", "lightbox"],
        "default_material": "Alu composite + chữ cắt laser",
        "default_unit": "cái",
        "sub_items": ["Cắt laser / in ấn", "Phụ kiện gắn", "Đèn LED backlit (nếu có)", "Lắp đặt"],
    },
    "Standee / Rollup": {
        "keywords": ["standee", "rollup", "roll-up", "x-banner", "banner đứng"],
        "default_material": "In PP / PVC",
        "default_unit": "cái",
        "sub_items": ["In ấn mặt banner", "Khung cuộn + túi đựng"],
    },
    "Màn hình / LED": {
        "keywords": ["màn hình", "man hinh", "led screen", "led wall", "screen", "monitor", "tivi"],
        "default_material": "LED P3 indoor / LCD rental",
        "default_unit": "m²",
        "sub_items": ["Thuê màn hình / LED", "Truss treo hoặc chân đứng", "Nguồn điện + cáp tín hiệu", "Kỹ thuật vận hành"],
    },
    "Hạng mục khác": {
        "keywords": [],
        "default_material": "Theo yêu cầu",
        "default_unit": "LS",
        "sub_items": ["Vật liệu chính", "Nhân công", "Lắp đặt"],
    },
}

MISSING_FIELD_RULES = [
    ("thickness", ["độ dày", "dày", "thickness", "mm"], "⚠ Chưa có độ dày vật liệu — giả định tiêu chuẩn ngành"),
    ("surface_finish", ["hoàn thiện", "finish", "phủ", "sơn", "lacquer"], "⚠ Chưa rõ hoàn thiện bề mặt — giả định matte"),
    ("qty", ["số lượng", "qty", "sl", "quantity"], "⚠ Chưa có số lượng — giả định 1 đơn vị"),
    ("structure", ["khung", "kết cấu", "structure", "frame"], "⚠ Chưa rõ kết cấu chịu lực — giả định khung sắt hộp chuẩn"),
]

# ── DATA CLASSES ──────────────────────────────────────────────────────────────
@dataclass
class LineItem:
    code: str
    category: str
    description: str
    material: str
    qty: float
    unit: str
    unit_price: float       # net cost
    waste_factor: float
    labour_pct: float
    transport_pct: float
    markup_pct: float
    vat_pct: float
    notes: str
    assumptions: List[str] = field(default_factory=list)

    @property
    def net_material(self) -> float:
        return self.qty * self.unit_price * (1 + self.waste_factor)

    @property
    def labour_cost(self) -> float:
        return self.net_material * self.labour_pct

    @property
    def transport_cost(self) -> float:
        return (self.net_material + self.labour_cost) * self.transport_pct

    @property
    def subtotal_cost(self) -> float:
        return self.net_material + self.labour_cost + self.transport_cost

    @property
    def selling_price(self) -> float:
        return self.subtotal_cost * (1 + self.markup_pct)

    @property
    def vat_amount(self) -> float:
        return self.selling_price * self.vat_pct

    @property
    def total_incl_vat(self) -> float:
        return self.selling_price + self.vat_amount


@dataclass
class Project:
    project_name: str
    client_name: str
    event_name: str
    venue: str
    event_date: str
    prepared_by: str
    quote_ref: str
    quote_date: str
    currency: str
    items: List[LineItem] = field(default_factory=list)

    @property
    def grand_selling(self) -> float:
        return sum(i.selling_price for i in self.items)

    @property
    def grand_vat(self) -> float:
        return sum(i.vat_amount for i in self.items)

    @property
    def grand_total(self) -> float:
        return sum(i.total_incl_vat for i in self.items)


# ── PRICE LIBRARY ────────────────────────────────────────────────────────────
def load_price_library(path: str = "sample_price_library.csv") -> Dict[str, float]:
    try:
        df = pd.read_csv(path)
        df.columns = [c.strip().lower() for c in df.columns]
        prices = {}
        for _, row in df.iterrows():
            key = str(row.get("ten_vat_tu", row.get("item", ""))).strip().lower()
            try:
                prices[key] = float(str(row.get("don_gia", row.get("unit_price", 0))).replace(",", ""))
            except Exception:
                pass
        return prices
    except Exception:
        return {}


def lookup_price(description: str, material: str, price_lib: Dict[str, float]) -> Optional[float]:
    search = (description + " " + material).lower()
    best_key, best_score = None, 0
    for k in price_lib:
        words = k.split()
        score = sum(1 for w in words if w in search)
        if score > best_score:
            best_score, best_key = score, k
    if best_key and best_score > 0:
        return price_lib[best_key]
    return None


DEFAULT_PRICES = {
    "In ấn bề mặt": 45_000,
    "Hiflex phủ bóng 540gsm": 40_000,
    "Khung sắt hộp 25x25": 85_000,
    "Chân đế ổn định": 150_000,
    "Vật liệu ốp mặt": 180_000,
    "Gỗ MDF 18mm": 120_000,
    "Fomex 5mm": 95_000,
    "Tấm vách": 110_000,
    "Sàn bục": 130_000,
    "Thảm phủ": 35_000,
    "Vinyl": 55_000,
    "Truss nhôm F34": 280_000,
    "Cắt laser": 200_000,
    "Chữ nổi alu": 350_000,
    "Đèn LED": 250_000,
    "In PP": 15_000,
    "LED P3": 800_000,
    "LCD rental": 500_000,
    "Nhân công lắp đặt": 500_000,
    "Vận chuyển": 300_000,
    "default": 200_000,
}


def get_price(description: str, material: str, price_lib: Dict[str, float]) -> float:
    combined = (description + " " + material).lower()
    lib_price = lookup_price(description, material, price_lib)
    if lib_price:
        return lib_price
    for k, v in DEFAULT_PRICES.items():
        if k.lower() in combined:
            return v
    return DEFAULT_PRICES["default"]


# ── TEXT EXTRACTION ──────────────────────────────────────────────────────────
def extract_text_from_pdf(file_bytes: bytes) -> str:
    text = ""
    if fitz:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            for page in doc:
                text += page.get_text() + "\n"
        except Exception:
            pass
    if not text.strip() and pdfplumber:
        try:
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text += t + "\n"
        except Exception:
            pass
    return text


def extract_text_from_image(file_bytes: bytes) -> str:
    if pytesseract is None:
        return ""
    try:
        img = Image.open(io.BytesIO(file_bytes))
        text = pytesseract.image_to_string(img, lang="vie+eng")
        return text
    except Exception:
        return ""


def extract_text(uploaded_file) -> str:
    ext = uploaded_file.name.lower().rsplit(".", 1)[-1]
    raw = uploaded_file.read()
    if ext == "pdf":
        return extract_text_from_pdf(raw)
    elif ext in ("jpg", "jpeg", "png", "bmp", "tiff", "tif", "webp"):
        return extract_text_from_image(raw)
    elif ext in ("txt", "csv"):
        try:
            return raw.decode("utf-8")
        except Exception:
            return raw.decode("latin-1", errors="replace")
    elif ext in ("dwg", "dxf", "skp"):
        return f"[{ext.upper()} file detected — text extraction not supported. Please convert to PDF or provide a text spec.]"
    return ""


# ── PARSING ──────────────────────────────────────────────────────────────────
DIM_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*[xX×*]\s*(\d+(?:[.,]\d+)?)"
    r"(?:\s*[xX×*]\s*(\d+(?:[.,]\d+)?))?",
    re.IGNORECASE
)
NUM_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(m2|m²|m3|m³|sqm|m\b|ml\b|cái|bộ|tấm|thanh|cuộn|hộp|ls|lot)\b", re.IGNORECASE)
QTY_RE = re.compile(r"(?:sl|số lượng|qty|số)\s*[:\-]?\s*(\d+)", re.IGNORECASE)


def parse_dimensions(text: str) -> Optional[Tuple[float, float, Optional[float]]]:
    m = DIM_RE.search(text)
    if m:
        try:
            w = float(m.group(1).replace(",", "."))
            h = float(m.group(2).replace(",", "."))
            d = float(m.group(3).replace(",", ".")) if m.group(3) else None
            return w, h, d
        except Exception:
            pass
    return None


def infer_category(text: str) -> str:
    tl = text.lower()
    for cat, info in EVENT_CATEGORIES.items():
        for kw in info["keywords"]:
            if kw in tl:
                return cat
    return "Hạng mục khác"


def parse_drawing_text(text: str) -> List[Dict[str, Any]]:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    parsed_items = []
    code_counter = 1

    for line in lines:
        if len(line) < 3:
            continue
        cat = infer_category(line)
        dims = parse_dimensions(line)
        qty = 1.0
        unit = EVENT_CATEGORIES[cat]["default_unit"]
        assumptions = []

        # Quantity detection
        qm = QTY_RE.search(line)
        if qm:
            try:
                qty = float(qm.group(1))
            except Exception:
                pass

        # Dimension-based area/length
        if dims:
            w, h, d = dims
            if unit == "m²":
                qty = round(w * h, 2)
                assumptions.append(f"Tính diện tích: {w}×{h} = {qty} m²")
            elif unit == "m":
                qty = w
                assumptions.append(f"Chiều dài: {w} m")

        # Unit override from line
        nm = NUM_RE.search(line)
        if nm and not dims:
            try:
                qty = float(nm.group(1).replace(",", "."))
                unit = UNIT_MAP.get(nm.group(2).lower().strip(), nm.group(2))
            except Exception:
                pass

        # Missing field detection
        for field_key, keywords, msg in MISSING_FIELD_RULES:
            found = any(kw in line.lower() for kw in keywords)
            if not found and field_key == "qty" and qty == 1.0 and not qm and not dims and not nm:
                assumptions.append(msg)
            elif not found and field_key == "thickness" and cat in ["Vách ngăn", "Bục bệ / Sàn nâng", "Booth / Gian hàng"]:
                assumptions.append(msg)

        cat_info = EVENT_CATEGORIES[cat]
        material = cat_info["default_material"]
        mat_match = re.search(r"(mdf|fomex|hiflex|alu|nhôm|gỗ|sắt|inox|kính|acrylic|led|lcd|pvc|pp)\w*", line, re.IGNORECASE)
        if mat_match:
            material = mat_match.group(0)

        parsed_items.append({
            "code": f"MNT-{code_counter:03d}",
            "category": cat,
            "description": line[:120],
            "material": material,
            "qty": qty,
            "unit": unit,
            "assumptions": assumptions,
            "sub_items": cat_info["sub_items"],
        })
        code_counter += 1

    return parsed_items


# ── ITEM BUILDER ──────────────────────────────────────────────────────────────
def build_line_items(
    parsed: List[Dict],
    price_lib: Dict[str, float],
    markup: float,
    vat: float,
    waste: float,
    labour: float,
    transport: float,
    expand_sub: bool,
) -> List[LineItem]:
    items = []
    code_ctr = 1

    for p in parsed:
        if expand_sub and p["sub_items"]:
            for si in p["sub_items"]:
                price = get_price(si, p["material"], price_lib)
                item = LineItem(
                    code=f"MNT-{code_ctr:03d}",
                    category=p["category"],
                    description=si,
                    material=p["material"],
                    qty=p["qty"],
                    unit=p["unit"],
                    unit_price=price,
                    waste_factor=waste,
                    labour_pct=labour,
                    transport_pct=transport,
                    markup_pct=markup,
                    vat_pct=vat,
                    notes=f"Nguồn: {p['description'][:60]}",
                    assumptions=p["assumptions"] if si == p["sub_items"][0] else [],
                )
                items.append(item)
                code_ctr += 1
        else:
            price = get_price(p["description"], p["material"], price_lib)
            item = LineItem(
                code=p["code"],
                category=p["category"],
                description=p["description"],
                material=p["material"],
                qty=p["qty"],
                unit=p["unit"],
                unit_price=price,
                waste_factor=waste,
                labour_pct=labour,
                transport_pct=transport,
                markup_pct=markup,
                vat_pct=vat,
                notes="",
                assumptions=p["assumptions"],
            )
            items.append(item)
            code_ctr += 1

    return items


# ── EXCEL EXPORT ──────────────────────────────────────────────────────────────
def build_excel(project: Project) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as writer:
        wb = writer.book

        # Formats
        hdr_fmt = wb.add_format({"bold": True, "bg_color": "#0B1320", "font_color": "#C8A96B",
                                  "border": 1, "align": "center", "valign": "vcenter", "text_wrap": True})
        cat_fmt = wb.add_format({"bold": True, "bg_color": "#232A31", "font_color": "#F5F1E8",
                                  "border": 1, "indent": 0})
        cell_fmt = wb.add_format({"border": 1, "valign": "top", "text_wrap": True})
        num_fmt = wb.add_format({"border": 1, "num_format": "#,##0", "align": "right"})
        num2_fmt = wb.add_format({"border": 1, "num_format": "#,##0.00", "align": "right"})
        total_fmt = wb.add_format({"bold": True, "bg_color": "#C8A96B", "border": 1,
                                    "num_format": "#,##0", "align": "right"})
        total_lbl = wb.add_format({"bold": True, "bg_color": "#C8A96B", "border": 1})
        note_fmt = wb.add_format({"italic": True, "font_color": "#7C8A7A", "border": 1, "text_wrap": True})
        title_fmt = wb.add_format({"bold": True, "font_size": 16, "font_color": "#0B1320"})
        info_fmt = wb.add_format({"font_color": "#232A31"})
        assumption_fmt = wb.add_format({"font_color": "#D96459", "italic": True, "border": 1, "text_wrap": True})

        # ── Commercial Quote Sheet ──────────────────────────────────────────
        ws = wb.add_worksheet("Báo giá thương mại")
        ws.set_column("A:A", 14)
        ws.set_column("B:B", 28)
        ws.set_column("C:C", 22)
        ws.set_column("D:D", 8)
        ws.set_column("E:E", 8)
        ws.set_column("F:F", 14)
        ws.set_column("G:G", 14)
        ws.set_column("H:H", 14)
        ws.set_column("I:I", 22)

        r = 0
        ws.merge_range(r, 0, r, 8, COMPANY_NAME.upper(), title_fmt)
        r += 1
        ws.merge_range(r, 0, r, 8, COMPANY_TAGLINE, info_fmt)
        r += 1
        ws.write(r, 0, COMPANY_ADDRESS, info_fmt)
        ws.write(r, 5, f"Tel: {COMPANY_PHONE}", info_fmt)
        r += 1
        ws.write(r, 0, f"Email: {COMPANY_EMAIL}", info_fmt)
        ws.write(r, 5, f"MST: {COMPANY_TAX}", info_fmt)
        r += 2

        ws.merge_range(r, 0, r, 8, "BÁO GIÁ DỊCH VỤ / COMMERCIAL QUOTATION", wb.add_format({
            "bold": True, "font_size": 14, "align": "center", "bg_color": "#0B1320",
            "font_color": "#C8A96B", "border": 1}))
        r += 2

        info_pairs = [
            ("Số báo giá:", project.quote_ref, "Ngày lập:", project.quote_date),
            ("Khách hàng:", project.client_name, "Sự kiện:", project.event_name),
            ("Dự án:", project.project_name, "Địa điểm:", project.venue),
            ("Ngày sự kiện:", project.event_date, "Người lập:", project.prepared_by),
        ]
        lbl_fmt = wb.add_format({"bold": True, "bg_color": "#F5F1E8", "border": 1})
        val_fmt = wb.add_format({"border": 1})
        for l1, v1, l2, v2 in info_pairs:
            ws.merge_range(r, 0, r, 1, l1, lbl_fmt)
            ws.merge_range(r, 2, r, 3, v1, val_fmt)
            ws.merge_range(r, 4, r, 5, l2, lbl_fmt)
            ws.merge_range(r, 6, r, 8, v2, val_fmt)
            r += 1
        r += 1

        # Header
        headers = ["Mã", "Mô tả hạng mục", "Chất liệu", "KL", "ĐVT", "Đơn giá (VND)", "Thành tiền (VND)", "VAT", "Ghi chú / Giả định"]
        for ci, h in enumerate(headers):
            ws.write(r, ci, h, hdr_fmt)
        ws.set_row(r, 28)
        r += 1

        current_cat = None
        for item in project.items:
            if item.category != current_cat:
                current_cat = item.category
                ws.merge_range(r, 0, r, 8, f"▶  {current_cat}", cat_fmt)
                r += 1
            ws.write(r, 0, item.code, cell_fmt)
            ws.write(r, 1, item.description, cell_fmt)
            ws.write(r, 2, item.material, cell_fmt)
            ws.write(r, 3, item.qty, num2_fmt)
            ws.write(r, 4, item.unit, cell_fmt)
            ws.write(r, 5, item.selling_price / max(item.qty, 0.001), num_fmt)
            ws.write(r, 6, item.selling_price, num_fmt)
            ws.write(r, 7, item.vat_amount, num_fmt)
            notes_text = item.notes
            if item.assumptions:
                notes_text += ("\n" if notes_text else "") + " | ".join(item.assumptions)
            ws.write(r, 8, notes_text, assumption_fmt if item.assumptions else note_fmt)
            r += 1

        r += 1
        ws.merge_range(r, 0, r, 5, "Cộng chưa VAT:", total_lbl)
        ws.write(r, 6, project.grand_selling, total_fmt)
        r += 1
        ws.merge_range(r, 0, r, 5, f"VAT ({int(DEFAULT_VAT*100)}%):", total_lbl)
        ws.write(r, 6, project.grand_vat, total_fmt)
        r += 1
        ws.merge_range(r, 0, r, 5, "TỔNG CỘNG (đã VAT):", total_lbl)
        ws.write(r, 6, project.grand_total, total_fmt)
        r += 3

        terms = [
            "ĐIỀU KHOẢN / TERMS & CONDITIONS",
            f"1. Báo giá có hiệu lực trong 15 ngày kể từ ngày lập.",
            f"2. Tiến độ thanh toán: 50% khi ký hợp đồng, 50% sau khi nghiệm thu.",
            f"3. Thời gian thi công: Thỏa thuận sau khi ký hợp đồng.",
            f"4. Các hạng mục đánh dấu ⚠ là giả định — cần xác nhận với khách hàng trước khi ký.",
            f"5. Giá trên chưa bao gồm chi phí điện, nước, vệ sinh tại venue.",
        ]
        for t in terms:
            if t == terms[0]:
                ws.merge_range(r, 0, r, 8, t, wb.add_format({"bold": True, "bg_color": "#F5F1E8"}))
            else:
                ws.merge_range(r, 0, r, 8, t, info_fmt)
            r += 1

        # ── Production Detail Sheet ─────────────────────────────────────────
        ws2 = wb.add_worksheet("Chi tiết production")
        ws2.set_column("A:A", 12)
        ws2.set_column("B:B", 28)
        ws2.set_column("C:C", 18)
        ws2.set_column("D:D", 8)
        ws2.set_column("E:E", 8)
        ws2.set_column("F:F", 12)
        ws2.set_column("G:G", 12)
        ws2.set_column("H:H", 12)
        ws2.set_column("I:I", 12)
        ws2.set_column("J:J", 12)
        ws2.set_column("K:K", 14)

        r2 = 0
        ws2.merge_range(r2, 0, r2, 10, "CHI TIẾT CHI PHÍ PRODUCTION (NỘI BỘ)", wb.add_format({
            "bold": True, "font_size": 13, "bg_color": "#232A31", "font_color": "#C8A96B", "align": "center"}))
        r2 += 1
        ws2.write(r2, 0, f"Dự án: {project.project_name}  |  Số BG: {project.quote_ref}  |  Ngày: {project.quote_date}", info_fmt)
        r2 += 2

        hdr2 = ["Mã", "Mô tả", "Vật liệu", "KL", "ĐVT", "Đơn giá net", "Vật tư",
                "Nhân công", "Vận chuyển", "Hao hụt", "Tổng cost"]
        for ci, h in enumerate(hdr2):
            ws2.write(r2, ci, h, hdr_fmt)
        ws2.set_row(r2, 24)
        r2 += 1

        current_cat2 = None
        for item in project.items:
            if item.category != current_cat2:
                current_cat2 = item.category
                ws2.merge_range(r2, 0, r2, 10, f"▶  {current_cat}", cat_fmt)
                r2 += 1
            mat_cost = item.qty * item.unit_price
            waste_cost = mat_cost * item.waste_factor
            ws2.write(r2, 0, item.code, cell_fmt)
            ws2.write(r2, 1, item.description, cell_fmt)
            ws2.write(r2, 2, item.material, cell_fmt)
            ws2.write(r2, 3, item.qty, num2_fmt)
            ws2.write(r2, 4, item.unit, cell_fmt)
            ws2.write(r2, 5, item.unit_price, num_fmt)
            ws2.write(r2, 6, mat_cost, num_fmt)
            ws2.write(r2, 7, item.labour_cost, num_fmt)
            ws2.write(r2, 8, item.transport_cost, num_fmt)
            ws2.write(r2, 9, waste_cost, num_fmt)
            ws2.write(r2, 10, item.subtotal_cost, num_fmt)
            r2 += 1

        r2 += 1
        ws2.merge_range(r2, 0, r2, 9, "TỔNG COST:", total_lbl)
        ws2.write(r2, 10, sum(i.subtotal_cost for i in project.items), total_fmt)
        r2 += 1
        ws2.merge_range(r2, 0, r2, 9, f"MARGIN ({int(DEFAULT_MARKUP*100)}%):", total_lbl)
        ws2.write(r2, 10, project.grand_selling - sum(i.subtotal_cost for i in project.items), total_fmt)
        r2 += 1
        ws2.merge_range(r2, 0, r2, 9, "DOANH THU (chưa VAT):", total_lbl)
        ws2.write(r2, 10, project.grand_selling, total_fmt)

        # ── Summary Sheet ───────────────────────────────────────────────────
        ws3 = wb.add_worksheet("Tóm tắt")
        ws3.set_column("A:A", 30)
        ws3.set_column("B:B", 20)
        r3 = 0
        ws3.merge_range(r3, 0, r3, 1, "TÓM TẮT BÁO GIÁ", wb.add_format({
            "bold": True, "font_size": 14, "bg_color": "#0B1320", "font_color": "#C8A96B", "align": "center"}))
        r3 += 2

        # Group by category
        cat_totals: Dict[str, float] = {}
        for item in project.items:
            cat_totals[item.category] = cat_totals.get(item.category, 0) + item.selling_price

        ws3.write(r3, 0, "Hạng mục", hdr_fmt)
        ws3.write(r3, 1, "Giá trị (VND)", hdr_fmt)
        r3 += 1
        for cat, total in cat_totals.items():
            ws3.write(r3, 0, cat, cell_fmt)
            ws3.write(r3, 1, total, num_fmt)
            r3 += 1
        r3 += 1
        ws3.write(r3, 0, "Tổng chưa VAT", total_lbl)
        ws3.write(r3, 1, project.grand_selling, total_fmt)
        r3 += 1
        ws3.write(r3, 0, f"VAT {int(DEFAULT_VAT*100)}%", total_lbl)
        ws3.write(r3, 1, project.grand_vat, total_fmt)
        r3 += 1
        ws3.write(r3, 0, "TỔNG (đã VAT)", total_lbl)
        ws3.write(r3, 1, project.grand_total, total_fmt)

    return buf.getvalue()


# ── PDF EXPORT ────────────────────────────────────────────────────────────────
def build_pdf(project: Project) -> bytes:
    if not REPORTLAB_OK:
        return b""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=15*mm, leftMargin=15*mm,
        topMargin=15*mm, bottomMargin=20*mm,
        title=f"Báo giá - {project.project_name}",
        author=COMPANY_NAME,
    )

    W, H = A4
    COL_W = W - 30*mm

    NAVY   = colors.HexColor("#0B1320")
    BRASS  = colors.HexColor("#C8A96B")
    PAPER  = colors.HexColor("#F5F1E8")
    CARBON = colors.HexColor("#232A31")
    CORAL  = colors.HexColor("#D96459")
    MOSS   = colors.HexColor("#7C8A7A")
    WHITE  = colors.white

    styles = getSampleStyleSheet()
    base = styles["Normal"]

    def sty(name, **kw):
        return ParagraphStyle(name, parent=base, **kw)

    co_style   = sty("co",   fontSize=18, fontName="Helvetica-Bold", textColor=NAVY,  leading=22)
    tag_style  = sty("tag",  fontSize=9,  fontName="Helvetica",      textColor=MOSS,  leading=12)
    ttl_style  = sty("ttl",  fontSize=13, fontName="Helvetica-Bold", textColor=BRASS, alignment=TA_CENTER, leading=16)
    lbl_style  = sty("lbl",  fontSize=8,  fontName="Helvetica-Bold", textColor=CARBON)
    val_style  = sty("val",  fontSize=8,  fontName="Helvetica",      textColor=NAVY)
    cat_style  = sty("cat",  fontSize=9,  fontName="Helvetica-Bold", textColor=PAPER)
    item_style = sty("itm",  fontSize=7.5, fontName="Helvetica",     textColor=NAVY)
    note_style = sty("nte",  fontSize=6.5, fontName="Helvetica-Oblique", textColor=MOSS)
    warn_style = sty("wrn",  fontSize=6.5, fontName="Helvetica-Oblique", textColor=CORAL)
    tot_style  = sty("tot",  fontSize=9,  fontName="Helvetica-Bold", textColor=NAVY)
    grand_style= sty("grd",  fontSize=11, fontName="Helvetica-Bold", textColor=BRASS, alignment=TA_RIGHT)
    terms_style= sty("trm",  fontSize=7,  fontName="Helvetica",      textColor=CARBON, leading=10)

    def fmt_vnd(n: float) -> str:
        return f"{n:,.0f}"

    story = []

    # Header
    header_data = [[
        Paragraph(COMPANY_NAME, co_style),
        Paragraph(
            f"{COMPANY_TAGLINE}<br/>"
            f"<font size='7' color='#7C8A7A'>{COMPANY_ADDRESS}</font><br/>"
            f"<font size='7' color='#7C8A7A'>{COMPANY_PHONE} | {COMPANY_EMAIL}</font>",
            tag_style
        )
    ]]
    hdr_tbl = Table(header_data, colWidths=[COL_W*0.4, COL_W*0.6])
    hdr_tbl.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LINEBELOW", (0,0), (-1,0), 0.5, BRASS),
        ("BOTTOMPADDING", (0,0), (-1,0), 8),
    ]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 6*mm))

    story.append(Paragraph("BÁO GIÁ DỊCH VỤ / COMMERCIAL QUOTATION", ttl_style))
    story.append(Spacer(1, 4*mm))

    # Project info
    info_data = [
        [Paragraph("Số báo giá:", lbl_style), Paragraph(project.quote_ref, val_style),
         Paragraph("Ngày lập:", lbl_style), Paragraph(project.quote_date, val_style)],
        [Paragraph("Khách hàng:", lbl_style), Paragraph(project.client_name, val_style),
         Paragraph("Sự kiện:", lbl_style), Paragraph(project.event_name, val_style)],
        [Paragraph("Dự án:", lbl_style), Paragraph(project.project_name, val_style),
         Paragraph("Địa điểm:", lbl_style), Paragraph(project.venue, val_style)],
        [Paragraph("Ngày SK:", lbl_style), Paragraph(project.event_date, val_style),
         Paragraph("Người lập:", lbl_style), Paragraph(project.prepared_by, val_style)],
    ]
    cw = [COL_W*0.13, COL_W*0.37, COL_W*0.13, COL_W*0.37]
    info_tbl = Table(info_data, colWidths=cw)
    info_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), PAPER),
        ("BACKGROUND", (2,0), (2,-1), PAPER),
        ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#DDD")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("PADDING", (0,0), (-1,-1), 4),
    ]))
    story.append(info_tbl)
    story.append(Spacer(1, 5*mm))
    story.append(HRFlowable(width=COL_W, thickness=1, color=BRASS))
    story.append(Spacer(1, 3*mm))

    # BOQ table header
    boq_header = ["Mã", "Mô tả hạng mục", "VL", "KL", "ĐVT", "Đơn giá", "Thành tiền", "VAT"]
    boq_cw = [
        COL_W*0.07, COL_W*0.33, COL_W*0.15,
        COL_W*0.06, COL_W*0.06, COL_W*0.12,
        COL_W*0.12, COL_W*0.09,
    ]

    def cell(txt, s): return Paragraph(str(txt), s)

    rows = [[cell(h, sty("bh", fontSize=7.5, fontName="Helvetica-Bold",
                          textColor=PAPER, alignment=TA_CENTER)) for h in boq_header]]
    row_styles = [
        ("BACKGROUND", (0,0), (-1,0), NAVY),
        ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#CCC")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("PADDING", (0,0), (-1,-1), 3),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [WHITE, colors.HexColor("#F9F7F4")]),
    ]

    current_cat = None
    row_idx = 1
    for item in project.items:
        if item.category != current_cat:
            current_cat = item.category
            cat_row = [cell(f"▶  {current_cat}", cat_style)] + [""] * 7
            rows.append(cat_row)
            row_styles += [
                ("SPAN", (0, row_idx), (7, row_idx)),
                ("BACKGROUND", (0, row_idx), (-1, row_idx), CARBON),
            ]
            row_idx += 1

        note_parts = []
        if item.notes:
            note_parts.append(f'<font color="#7C8A7A">{item.notes}</font>')
        if item.assumptions:
            for a in item.assumptions:
                note_parts.append(f'<font color="#D96459">{a}</font>')
        desc_content = f"{item.description}"
        if note_parts:
            desc_content += "<br/>" + "<br/>".join(note_parts)

        desc_para = Paragraph(desc_content, item_style)
        rows.append([
            cell(item.code, item_style),
            desc_para,
            cell(item.material, note_style),
            cell(f"{item.qty:,.2f}", sty("rn", fontSize=7.5, fontName="Helvetica", alignment=TA_RIGHT)),
            cell(item.unit, item_style),
            cell(fmt_vnd(item.selling_price / max(item.qty, 0.001)),
                 sty("rn2", fontSize=7.5, fontName="Helvetica", alignment=TA_RIGHT)),
            cell(fmt_vnd(item.selling_price),
                 sty("rn3", fontSize=7.5, fontName="Helvetica", alignment=TA_RIGHT)),
            cell(fmt_vnd(item.vat_amount),
                 sty("rn4", fontSize=7.5, fontName="Helvetica", alignment=TA_RIGHT)),
        ])
        row_idx += 1

    boq_tbl = Table(rows, colWidths=boq_cw, repeatRows=1)
    boq_tbl.setStyle(TableStyle(row_styles))
    story.append(boq_tbl)
    story.append(Spacer(1, 4*mm))

    # Totals
    tot_data = [
        ["", "", "Cộng chưa VAT:", fmt_vnd(project.grand_selling)],
        ["", "", f"VAT ({int(DEFAULT_VAT*100)}%):", fmt_vnd(project.grand_vat)],
        ["", "", "TỔNG CỘNG:", fmt_vnd(project.grand_total)],
    ]
    tot_cw = [COL_W*0.4, COL_W*0.2, COL_W*0.2, COL_W*0.2]
    tot_tbl = Table(tot_data, colWidths=tot_cw)
    tot_tbl.setStyle(TableStyle([
        ("ALIGN", (2,0), (-1,-1), "RIGHT"),
        ("FONTNAME", (2,0), (2,-1), "Helvetica-Bold"),
        ("FONTNAME", (3,0), (3,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("FONTSIZE", (2,2), (3,2), 11),
        ("FONTNAME", (2,2), (3,2), "Helvetica-Bold"),
        ("TEXTCOLOR", (3,2), (3,2), BRASS),
        ("LINEABOVE", (2,2), (3,2), 1, BRASS),
        ("LINEBELOW", (2,2), (3,2), 1, BRASS),
        ("ROWBACKGROUNDS", (2,2), (3,2), [PAPER]),
        ("PADDING", (0,0), (-1,-1), 4),
    ]))
    story.append(tot_tbl)
    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width=COL_W, thickness=0.5, color=MOSS))
    story.append(Spacer(1, 3*mm))

    # Terms
    story.append(Paragraph("ĐIỀU KHOẢN / TERMS & CONDITIONS", sty("ttt", fontSize=8, fontName="Helvetica-Bold", textColor=NAVY)))
    story.append(Spacer(1, 2*mm))
    terms_list = [
        "1. Báo giá có hiệu lực 15 ngày kể từ ngày lập.",
        "2. Thanh toán: 50% khi ký hợp đồng, 50% sau nghiệm thu.",
        "3. Thời gian thi công thỏa thuận sau khi ký hợp đồng.",
        "4. Hạng mục đánh dấu ⚠ là giả định — cần xác nhận trước khi ký.",
        "5. Chưa bao gồm chi phí điện, nước, vệ sinh tại venue.",
    ]
    for t in terms_list:
        story.append(Paragraph(t, terms_style))
    story.append(Spacer(1, 6*mm))

    # Signature block
    sig_data = [
        [Paragraph("ĐẠI DIỆN KHÁCH HÀNG", lbl_style), "",
         Paragraph("ĐẠI DIỆN MINT PRODUCTION", lbl_style)],
        [Paragraph("(Ký, ghi rõ họ tên)", note_style), "",
         Paragraph("(Ký, ghi rõ họ tên)", note_style)],
        ["", "", ""],
        ["", "", ""],
        ["", "", ""],
        [Paragraph(".........................", item_style), "",
         Paragraph(f"{project.prepared_by}", item_style)],
    ]
    sig_cw = [COL_W*0.4, COL_W*0.2, COL_W*0.4]
    sig_tbl = Table(sig_data, colWidths=sig_cw)
    sig_tbl.setStyle(TableStyle([
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
    ]))
    story.append(sig_tbl)

    doc.build(story)
    return buf.getvalue()


# ── STREAMLIT UI ──────────────────────────────────────────────────────────────
def main():
    st.set_page_config(
        page_title="Mint Production Estimator",
        page_icon="🏗️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # ── CSS ──────────────────────────────────────────────────────────────────
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600&family=Source+Sans+3:wght@300;400;600&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, [class*="css"] {
        font-family: 'Source Sans 3', sans-serif;
        background: #F5F1E8;
    }
    .main { background: #F5F1E8; }

    /* Header bar */
    .mint-header {
        background: linear-gradient(135deg, #0B1320 0%, #232A31 100%);
        padding: 1.5rem 2rem;
        border-bottom: 3px solid #C8A96B;
        margin: -1rem -1rem 1.5rem -1rem;
    }
    .mint-header h1 {
        font-family: 'Playfair Display', serif;
        color: #C8A96B;
        font-size: 1.8rem;
        margin: 0;
        letter-spacing: 0.02em;
    }
    .mint-header p {
        color: #7C8A7A;
        margin: 0.2rem 0 0 0;
        font-size: 0.85rem;
        font-family: 'JetBrains Mono', monospace;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: #0B1320 !important;
        border-right: 2px solid #C8A96B;
    }
    section[data-testid="stSidebar"] * { color: #F5F1E8 !important; }
    section[data-testid="stSidebar"] .stTextInput input,
    section[data-testid="stSidebar"] .stNumberInput input,
    section[data-testid="stSidebar"] .stSelectbox select {
        background: #232A31 !important;
        color: #F5F1E8 !important;
        border: 1px solid #C8A96B !important;
    }

    /* Cards */
    .mint-card {
        background: white;
        border: 1px solid #E8E2D6;
        border-radius: 4px;
        padding: 1.2rem 1.5rem;
        margin-bottom: 1rem;
        box-shadow: 0 1px 4px rgba(11,19,32,0.06);
    }
    .mint-card-title {
        font-family: 'Playfair Display', serif;
        color: #0B1320;
        font-size: 1rem;
        font-weight: 600;
        border-bottom: 2px solid #C8A96B;
        padding-bottom: 0.4rem;
        margin-bottom: 0.8rem;
    }

    /* Warning / assumption tags */
    .assumption-tag {
        display: inline-block;
        background: #FEF3F0;
        color: #D96459;
        border: 1px solid #D96459;
        border-radius: 2px;
        font-size: 0.7rem;
        padding: 1px 6px;
        margin: 1px 2px;
        font-family: 'JetBrains Mono', monospace;
    }

    /* Total box */
    .total-box {
        background: #0B1320;
        border: 2px solid #C8A96B;
        border-radius: 4px;
        padding: 1rem 1.5rem;
        text-align: right;
    }
    .total-box .label { color: #7C8A7A; font-size: 0.8rem; }
    .total-box .amount {
        color: #C8A96B;
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.6rem;
        font-weight: 600;
    }

    /* Metric override */
    [data-testid="metric-container"] {
        background: white;
        border: 1px solid #E8E2D6;
        padding: 0.8rem 1rem;
        border-radius: 4px;
        border-left: 3px solid #C8A96B;
    }

    /* Section labels */
    .section-eyebrow {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.65rem;
        color: #C8A96B;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        margin-bottom: 0.2rem;
    }

    /* Dataframe */
    .dataframe { font-size: 0.78rem !important; }

    /* Buttons */
    .stDownloadButton > button {
        background: #0B1320 !important;
        color: #C8A96B !important;
        border: 1px solid #C8A96B !important;
        border-radius: 2px !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.8rem !important;
        padding: 0.4rem 1.2rem !important;
        transition: all 0.2s;
    }
    .stDownloadButton > button:hover {
        background: #C8A96B !important;
        color: #0B1320 !important;
    }
    </style>
    """, unsafe_allow_html=True)

    # ── Header ───────────────────────────────────────────────────────────────
    st.markdown(f"""
    <div class="mint-header">
        <h1>⬡ Mint Production Estimator</h1>
        <p>{VERSION}  ·  Event Fabrication Quotation System</p>
    </div>
    """, unsafe_allow_html=True)

    # ── Sidebar ───────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### 📋 Thông tin dự án")
        proj_name   = st.text_input("Tên dự án", value="Event Production 2026")
        client_name = st.text_input("Khách hàng", value="")
        event_name  = st.text_input("Tên sự kiện", value="")
        venue       = st.text_input("Địa điểm", value="")
        event_date  = st.text_input("Ngày sự kiện", value="")
        prepared_by = st.text_input("Người lập báo giá", value="")
        quote_ref   = st.text_input("Số báo giá", value=f"MNT-{date.today().strftime('%y%m%d')}-001")
        currency    = st.selectbox("Đơn vị tiền tệ", ["VND", "USD"])

        st.markdown("---")
        st.markdown("### ⚙️ Thông số chi phí")
        markup_pct    = st.slider("Markup (%)", 5, 60, int(DEFAULT_MARKUP*100)) / 100
        vat_pct       = st.slider("VAT (%)", 0, 15, int(DEFAULT_VAT*100)) / 100
        waste_pct     = st.slider("Hao hụt (%)", 0, 20, int(DEFAULT_WASTE_FACTOR*100)) / 100
        labour_pct    = st.slider("Nhân công (% của vật tư)", 10, 60, int(DEFAULT_LABOUR_RATE*100)) / 100
        transport_pct = st.slider("Vận chuyển (%)", 2, 15, int(DEFAULT_TRANSPORT_RATE*100)) / 100
        expand_sub    = st.checkbox("Bóc tách sub-items chi tiết", value=True)

        st.markdown("---")
        st.markdown("### 📂 File giá nội bộ")
        price_file = st.file_uploader("Upload bảng giá (.csv)", type=["csv"])

    # Load price lib
    if price_file:
        price_lib = load_price_library(price_file.name)
        # write temp
        tmp = f"/tmp/{price_file.name}"
        with open(tmp, "wb") as f:
            f.write(price_file.read())
        price_lib = load_price_library(tmp)
    else:
        price_lib = load_price_library("sample_price_library.csv")

    # ── Main area ─────────────────────────────────────────────────────────────
    tab_upload, tab_manual, tab_quote = st.tabs(["📁 Upload bản vẽ", "✏️ Nhập tay", "📄 Báo giá"])

    raw_items: List[Dict] = []

    # ── TAB 1: Upload ─────────────────────────────────────────────────────────
    with tab_upload:
        st.markdown('<div class="section-eyebrow">Bước 1 — Tải bản vẽ kỹ thuật lên</div>', unsafe_allow_html=True)
        uploaded_files = st.file_uploader(
            "PDF / JPG / PNG / TXT / CSV",
            type=["pdf", "jpg", "jpeg", "png", "bmp", "tiff", "txt", "csv", "dwg", "dxf", "skp"],
            accept_multiple_files=True,
        )

        if uploaded_files:
            all_text = ""
            for uf in uploaded_files:
                with st.spinner(f"Đang đọc {uf.name}..."):
                    t = extract_text(uf)
                    all_text += f"\n--- {uf.name} ---\n{t}\n"

            with st.expander("📝 Nội dung trích xuất (raw)", expanded=False):
                st.text_area("", all_text, height=200, label_visibility="collapsed")

            parsed = parse_drawing_text(all_text)
            st.session_state["parsed_items"] = parsed

            st.success(f"✅ Bóc tách được **{len(parsed)} hạng mục** từ {len(uploaded_files)} file.")

            # Show parsed table
            st.markdown('<div class="section-eyebrow">Hạng mục bóc tách</div>', unsafe_allow_html=True)
            if parsed:
                df_preview = pd.DataFrame([{
                    "Mã": p["code"],
                    "Danh mục": p["category"],
                    "Mô tả": p["description"][:60],
                    "Vật liệu": p["material"],
                    "KL": p["qty"],
                    "ĐVT": p["unit"],
                    "⚠ Giả định": len(p["assumptions"]),
                } for p in parsed])
                st.dataframe(df_preview, use_container_width=True, hide_index=True)

                # Show assumptions summary
                all_assumptions = []
                for p in parsed:
                    for a in p["assumptions"]:
                        all_assumptions.append({"Hạng mục": p["description"][:50], "Giả định": a})
                if all_assumptions:
                    st.markdown("#### ⚠️ Các giả định cần xác nhận với khách hàng")
                    st.dataframe(pd.DataFrame(all_assumptions), use_container_width=True, hide_index=True)
        else:
            st.info("Chưa có file nào được upload. Kéo thả bản vẽ PDF, ảnh scan, hoặc file text vào đây.")

    # ── TAB 2: Manual Input ───────────────────────────────────────────────────
    with tab_manual:
        st.markdown('<div class="section-eyebrow">Nhập hạng mục thủ công</div>', unsafe_allow_html=True)
        st.markdown("Mỗi hàng một hạng mục. Format gợi ý: `Backdrop 6x3m hiflex, SL: 2`")

        manual_text = st.text_area(
            "Danh sách hạng mục:",
            height=200,
            placeholder="Backdrop phông sân khấu 8x4m hiflex\nBooth gian hàng 3x3m gỗ MDF\nTruss F34 12m\nStandee rollup 0.8x2m, SL: 5\n...",
        )
        if st.button("🔍 Bóc tách hạng mục", type="primary"):
            if manual_text.strip():
                parsed_manual = parse_drawing_text(manual_text)
                st.session_state["parsed_items"] = parsed_manual
                st.success(f"✅ Bóc tách được {len(parsed_manual)} hạng mục.")
                df_m = pd.DataFrame([{
                    "Mã": p["code"], "Danh mục": p["category"],
                    "Mô tả": p["description"][:60],
                    "Vật liệu": p["material"], "KL": p["qty"], "ĐVT": p["unit"],
                } for p in parsed_manual])
                st.dataframe(df_m, use_container_width=True, hide_index=True)

        # Sample data
        st.markdown("---")
        st.markdown("#### Hoặc dùng dữ liệu mẫu để test")
        if st.button("📋 Load dữ liệu mẫu"):
            sample = (
                "Backdrop phông chính sân khấu 10x5m hiflex phủ bóng\n"
                "Booth gian hàng thương hiệu 4x3m gỗ MDF fomex\n"
                "Sân khấu nâng bục bệ 8x6m sàn gỗ thảm đỏ\n"
                "Truss nhôm F34 hệ treo 20m\n"
                "Vách ngăn khu vực VIP fomex 5mm 15m dài\n"
                "Bục bệ podium MC 1.2x0.6m gỗ\n"
                "Logo nổi công ty alu composite 2x1m\n"
                "Standee rollup 0.8x2m, SL: 10\n"
                "LED screen P3 6x3m\n"
            )
            parsed_sample = parse_drawing_text(sample)
            st.session_state["parsed_items"] = parsed_sample
            st.success(f"✅ Loaded {len(parsed_sample)} hạng mục mẫu.")
            df_s = pd.DataFrame([{
                "Mã": p["code"], "Danh mục": p["category"],
                "Mô tả": p["description"][:60],
                "Vật liệu": p["material"], "KL": p["qty"], "ĐVT": p["unit"],
            } for p in parsed_sample])
            st.dataframe(df_s, use_container_width=True, hide_index=True)

    # ── TAB 3: Quote ──────────────────────────────────────────────────────────
    with tab_quote:
        parsed_items = st.session_state.get("parsed_items", [])

        if not parsed_items:
            st.info("Chưa có hạng mục. Hãy upload bản vẽ hoặc nhập tay ở tab trước.")
            st.stop()

        # Build line items
        items = build_line_items(
            parsed_items, price_lib,
            markup_pct, vat_pct, waste_pct, labour_pct, transport_pct,
            expand_sub,
        )

        project = Project(
            project_name=proj_name,
            client_name=client_name or "(Chưa nhập)",
            event_name=event_name or "(Chưa nhập)",
            venue=venue or "(Chưa nhập)",
            event_date=event_date or "(Chưa nhập)",
            prepared_by=prepared_by or "Mint Production",
            quote_ref=quote_ref,
            quote_date=date.today().strftime("%d/%m/%Y"),
            currency=currency,
            items=items,
        )

        # KPI strip
        st.markdown('<div class="section-eyebrow">Tổng quan báo giá</div>', unsafe_allow_html=True)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Số hạng mục", len(items))
        k2.metric("Cộng chưa VAT", f"{project.grand_selling:,.0f} {currency}")
        k3.metric(f"VAT {int(vat_pct*100)}%", f"{project.grand_vat:,.0f} {currency}")
        k4.metric("TỔNG CỘNG", f"{project.grand_total:,.0f} {currency}")

        st.markdown("---")

        # BOQ table
        st.markdown('<div class="section-eyebrow">Bảng báo giá chi tiết</div>', unsafe_allow_html=True)

        boq_rows = []
        for item in items:
            assume_text = " | ".join(item.assumptions) if item.assumptions else ""
            boq_rows.append({
                "Mã": item.code,
                "Danh mục": item.category,
                "Mô tả": item.description,
                "Vật liệu": item.material,
                "KL": round(item.qty, 2),
                "ĐVT": item.unit,
                f"Đơn giá ({currency})": round(item.selling_price / max(item.qty, 0.001)),
                f"Thành tiền ({currency})": round(item.selling_price),
                f"VAT ({currency})": round(item.vat_amount),
                f"Cộng VAT ({currency})": round(item.total_incl_vat),
                "⚠ Giả định": assume_text,
            })

        df_boq = pd.DataFrame(boq_rows)
        st.dataframe(df_boq, use_container_width=True, hide_index=True)

        # Category breakdown
        st.markdown("---")
        st.markdown('<div class="section-eyebrow">Phân bổ theo danh mục</div>', unsafe_allow_html=True)

        cat_totals: Dict[str, float] = {}
        for item in items:
            cat_totals[item.category] = cat_totals.get(item.category, 0) + item.selling_price

        c1, c2 = st.columns([1, 1])
        with c1:
            cat_df = pd.DataFrame([
                {"Danh mục": k, f"Giá trị ({currency})": round(v),
                 "Tỷ lệ (%)": round(v / project.grand_selling * 100, 1) if project.grand_selling else 0}
                for k, v in sorted(cat_totals.items(), key=lambda x: -x[1])
            ])
            st.dataframe(cat_df, use_container_width=True, hide_index=True)
        with c2:
            st.markdown('<div class="total-box">'
                        '<div class="label">Cộng chưa VAT</div>'
                        f'<div class="amount">{project.grand_selling:,.0f}</div>'
                        f'<div class="label" style="margin-top:0.5rem">+ VAT {int(vat_pct*100)}%: {project.grand_vat:,.0f}</div>'
                        '<hr style="border-color:#C8A96B;margin:0.5rem 0"/>'
                        '<div class="label">TỔNG CỘNG (đã VAT)</div>'
                        f'<div class="amount">{project.grand_total:,.0f} {currency}</div>'
                        '</div>', unsafe_allow_html=True)

        # Assumptions summary
        all_warns = [(i.code, w) for i in items for w in i.assumptions]
        if all_warns:
            st.markdown("---")
            st.markdown("#### ⚠️ Danh sách giả định — Cần xác nhận trước khi gửi khách")
            warn_df = pd.DataFrame(all_warns, columns=["Mã hạng mục", "Giả định"])
            st.dataframe(warn_df, use_container_width=True, hide_index=True)

        # Downloads
        st.markdown("---")
        st.markdown('<div class="section-eyebrow">Xuất báo giá</div>', unsafe_allow_html=True)
        d1, d2, d3 = st.columns(3)

        with d1:
            excel_bytes = build_excel(project)
            fname_excel = f"{quote_ref.replace('/', '-')}_BaoGia.xlsx"
            st.download_button(
                "⬇ Tải Excel (Commercial + Production)",
                data=excel_bytes,
                file_name=fname_excel,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        with d2:
            if REPORTLAB_OK:
                pdf_bytes = build_pdf(project)
                fname_pdf = f"{quote_ref.replace('/', '-')}_BaoGia.pdf"
                st.download_button(
                    "⬇ Tải PDF (Gửi khách)",
                    data=pdf_bytes,
                    file_name=fname_pdf,
                    mime="application/pdf",
                )
            else:
                st.warning("ReportLab chưa cài — PDF không khả dụng.")

        with d3:
            csv_bytes = df_boq.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            st.download_button(
                "⬇ Tải CSV (raw data)",
                data=csv_bytes,
                file_name=f"{quote_ref.replace('/', '-')}_raw.csv",
                mime="text/csv",
            )


if __name__ == "__main__":
    main()
