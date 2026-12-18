"""Server-side Excel (.xlsx) parser and exporter replacing external CDN xlsx.full.min.js."""

from __future__ import annotations

import datetime as dt
import io
from typing import Any

from openpyxl import Workbook, load_workbook

from app.data_store import HistoricalDataStore, is_num

HIST_MAP: dict[str, tuple[str, str, float]] = {
    "INV_OLE1": ("OLE1", "Tank inventory (T)", 1.0),
    "INV_OLE2": ("OLE2", "Tank inventory (T)", 1.0),
    "INV_OLE3": ("OLE3", "Tank inventory (T)", 1.0),
    "INV_OLE4": ("OLE4", "Tank level %, × 80 = tons", 80.0),
    "RD1": ("OLE1", "Ethylene R/D", 1.0),
    "RD21": ("OLE2/1", "PROD2, also used as R/D", 1.0 / 1000.0),
    "RD22": ("OLE2/2", "PROD2, also used as R/D", 1.0 / 1000.0),
    "RD3": ("OLE3", "PROD2, also used as R/D", 1.0),
    "RD4": ("OLE4", "PROD2, also used as R/D", 1.0),
    "BU1": ("OLE1", "Ethylene B/U", 1.0),
    "BU2": ("OLE2", "Ethylene B/U", 1.0 / 1000.0),
    "BU3": ("OLE3", "Ethylene B/U", 1.0),
    "BU4_1": ("OLE4", "B/U1 (net B/U = B/U1 − B/U2)", 1.0),
    "BU4_2": ("OLE4", "PROD1, also used as B/U2", 1.0),
}

TAG_MAP: dict[str, tuple[str, str, float]] = {
    "FEED_ETH_A": ("OLE2/2 feed", "HGP-73FI014C.PV", 1.0),
    "FEED_ETH_B": ("OLE2/2 feed", "I4-FI19060.PV", 1.0),
    "FEED_ETH_C": ("OLE2/2 feed", "I4-FC19058.PV", 1.0 / 1000.0),
    "FEED_PRO": ("OLE2/2 feed", "I4-FC300401.PV", 1.0 / 1000.0),
    "FEED_LPG": ("OLE2/2 feed", "I4-FC300101.PV", 1.0 / 1000.0),
    "PROD_OLE1": ("OLE1", "LDCS-32", 1.0),
    "PROD1_21": ("OLE2/1", "I4-FC4780.PV", 1.0 / 1000.0),
    "PROD1_22": ("OLE2/2", "I4-FC360502.PV", 1.0 / 1000.0),
    "PROD1_3": ("OLE3", "CK-13FI006.PV", 1.0),
}

TEMPLATE_COLS: list[tuple[str, str, str, str, str]] = [
    ("INV_OLE1", "OLE1", "Tank inventory (T)", "LDCS-22", "T"),
    ("RD1", "OLE1", "Ethylene R/D", "L14FI021", "T/H"),
    ("BU1", "OLE1", "Ethylene B/U", "47FI011", "T/H"),
    ("PROD_OLE1", "OLE1", "Ethylene product", "LDCS-32", "T/H"),
    ("BU4_2", "OLE4", "PROD1, also used as B/U2", "OP4-813FI012.PV", "T/H"),
    ("RD4", "OLE4", "PROD2, also used as R/D", "OP4-814FC041.PV", "T/H"),
    ("BU4_1", "OLE4", "B/U1 (net B/U = B/U1 − B/U2)", "OP4-854FI001.PV", "T/H"),
    ("INV_OLE4", "OLE4", "Tank level %, × 80 = tons", "OP4-847LI001.PV", "%"),
    ("PROD1_21", "OLE2/1", "PROD1", "I4-FC4780.PV", "kg/h"),
    ("RD21", "OLE2/1", "PROD2, also used as R/D", "I4-Fc6101.PV", "kg/h"),
    ("PROD1_22", "OLE2/2", "PROD1", "I4-FC360502.PV", "kg/h"),
    ("RD22", "OLE2/2", "PROD2, also used as R/D", "I4-FC341801.PV", "kg/h"),
    ("INV_OLE2", "OLE2", "Tank inventory (T)", "I4-WI15301.pv", "T"),
    ("BU2", "OLE2", "Ethylene B/U", "I4-FI15304.PV", "kg/h"),
    ("FEED_ETH_A", "OLE2/2 feed", "Ethane", "HGP-73FI014C.PV", "T/H"),
    ("FEED_ETH_B", "OLE2/2 feed", "Ethane", "I4-FI19060.PV", "T/H"),
    ("FEED_ETH_C", "OLE2/2 feed", "Ethane", "I4-FC19058.PV", "kg/h"),
    ("FEED_PRO", "OLE2/2 feed", "Propane", "I4-FC300401.PV", "kg/h"),
    ("FEED_LPG", "OLE2/2 feed", "LPG", "I4-FC300101.PV", "kg/h"),
    ("INV_OLE3", "OLE3", "Tank inventory (T)", "CK-47LI006-TON.CPV", "T"),
    ("PROD1_3", "OLE3", "PROD1", "CK-13FI006.PV", "T/H"),
    ("RD3", "OLE3", "PROD2, also used as R/D", "CK-14FC007.PV", "T/H"),
    ("BU3", "OLE3", "Ethylene B/U", "CK-47FI011.PV", "T/H"),
]


def _norm(s: Any) -> str:
    if s is None:
        return ""
    return " ".join(str(s).replace("\xa0", " ").split()).lower()


def _norm_tag(s: Any) -> str:
    return _norm(s).split(" ")[0].split("(")[0]


def _scale_of(key: str) -> float:
    return HIST_MAP[key][2] if key in HIST_MAP else TAG_MAP[key][2]


def _parse_date_cell(val: Any) -> str | None:
    if isinstance(val, dt.datetime):
        return val.date().isoformat()
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        base = dt.date(1899, 12, 30)
        return (base + dt.timedelta(days=int(val))).isoformat()
    if isinstance(val, str):
        text = val.strip()
        if not text:
            return None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                return dt.datetime.strptime(text[:10], fmt).date().isoformat()
            except ValueError:
                continue
    return None


def parse_excel_bytes(payload: bytes, file_name: str) -> dict[str, Any]:
    """Parse an uploaded .xlsx workbook matching rows 1-3 (Plant / Description / PI tag)."""
    wb = load_workbook(io.BytesIO(payload), data_only=True, read_only=True)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    if len(rows) < 4:
        raise ValueError("Workbook has fewer than 4 rows (expected rows 1-3 = Plant / Description / PI tag).")

    plant, desc, tags = rows[0], rows[1], rows[2]
    ncol = max(len(plant), len(desc), len(tags))

    def cell(arr: list[Any], idx: int) -> Any:
        return arr[idx] if idx < len(arr) else None

    col_of: dict[str, int | None] = {}
    for k, (p, d, _) in HIST_MAP.items():
        hits = [j for j in range(1, ncol) if _norm(cell(plant, j)) == _norm(p) and _norm(cell(desc, j)) == _norm(d)]
        if len(hits) != 1:
            raise ValueError(f"Expected 1 column for [{p}] '{d}', found {len(hits)}.")
        col_of[k] = hits[0]

    for k, (p, t, _) in TAG_MAP.items():
        hits = [
            j
            for j in range(1, ncol)
            if _norm(cell(plant, j)) == _norm(p) and _norm_tag(cell(tags, j)) == _norm_tag(t)
        ]
        if len(hits) > 1:
            raise ValueError(f"Multiple columns found for [{p}] tag '{t}'.")
        col_of[k] = hits[0] if hits else None

    dates: list[str] = []
    cols: dict[str, list[float | None]] = {k: [] for k in (*HIST_MAP.keys(), *TAG_MAP.keys())}
    for r in rows[3:]:
        if not r:
            continue
        iso = _parse_date_cell(r[0])
        if not iso:
            continue
        dates.append(iso)
        for k, (_, _, scale) in HIST_MAP.items():
            idx = col_of[k]
            raw = cell(r, idx) if idx is not None else None
            cols[k].append(float(raw) * scale if is_num(raw) else None)
        for k, (_, _, scale) in TAG_MAP.items():
            idx = col_of[k]
            raw = cell(r, idx) if idx is not None else None
            cols[k].append(float(raw) * scale if is_num(raw) else None)

    if not dates:
        raise ValueError("No valid dated rows found starting at row 4.")
    return {"file": file_name, "dates": dates, "cols": cols}


def export_excel_bytes(store: HistoricalDataStore, dates: list[str]) -> bytes:
    """Export an .xlsx workbook in the exact template layout with an Instructions sheet."""
    wb = Workbook()
    ws = wb.active
    if ws is None:
        raise RuntimeError("Failed to initialize active worksheet.")
    ws.title = "Data"

    ws.append([None, *(c[1] for c in TEMPLATE_COLS)])
    ws.append([None, *(c[2] for c in TEMPLATE_COLS)])
    ws.append([None, *(c[3] for c in TEMPLATE_COLS)])

    for d in dates:
        idx = store.dates.index(d) if d in store.dates else -1
        row: list[Any] = [dt.date.fromisoformat(d)]
        for key, *_ in TEMPLATE_COLS:
            arr = store.cols.get(key)
            val = arr[idx] if (arr is not None and 0 <= idx < len(arr)) else None
            row.append(round(float(val) / _scale_of(key), 6) if is_num(val) else None)
        ws.append(row)

    wi = wb.create_sheet("Instructions")
    wi.append(["Ethylene Network Optimizer — Input Template (Server-Side Export)"])
    wi.append(["Keep rows 1-3 of sheet 'Data' unchanged (Plant / Description / PI tag)."])
    wi.append(["Put one date per row starting from row 4 in column A (YYYY-MM-DD or Excel Date)."])
    wi.append([])
    wi.append(["Plant", "Description", "PI tag", "Unit"])
    for _, plant, desc, tag, unit in TEMPLATE_COLS:
        wi.append([plant, desc, tag, unit])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
