"""Historical PI dataset store, OLE2/2 feed mode detection, and Plant RUN/SD rules."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, TypeGuard

from app.models import RD_KEYS, FeedMode, ModeSource, PlantRunStatus

MODES: tuple[FeedMode, ...] = ("Ethane", "Propane", "Mixed")

PROD_PARTS: dict[str, tuple[str, ...]] = {
    "RD1": ("PROD_OLE1",),
    "RD4": ("BU4_2", "RD4"),
    "RD21": ("PROD1_21", "RD21"),
    "RD22": ("PROD1_22", "RD22"),
    "RD3": ("PROD1_3", "RD3"),
}

# Representative multi-regime historical PI dataset extracted verbatim from Historicla_data_011026-131126.xlsx
# Covers: OLE1 SD (2025-01-01..03), Ethane mode (2025-01-04..05), Propane mode (2025-04-06..08),
# Mixed mode & recent 2026-11 operational days (2026-11-18..23).
EMBEDDED_DATA: dict[str, Any] = {
    "file": "Historicla_data_011026-131126.xlsx (Embedded Multi-Regime Sample)",
    "dates": [
        "2025-01-01",
        "2025-01-04",
        "2025-04-06",
        "2025-04-07",
        "2025-04-08",
        "2026-11-16",
        "2026-11-17",
        "2026-11-18",
        "2026-11-19",
        "2026-11-20",
        "2026-11-21",
        "2026-11-22",
        "2026-11-23",
    ],
    "cols": {
        "INV_OLE1": [1701.58, 1661.42, 3336.97, 3361.14, 3399.11, 2174.91, 1894.46, 1618.57, 1459.68, 1519.81, 1565.58, 1621.23, 1740.70],
        "INV_OLE2": [4449.25, 4682.48, 1778.00, 1716.30, 1756.89, 2892.72, 2438.32, 2366.30, 2286.31, 2236.01, 2254.27, 2416.62, 2559.52],
        "INV_OLE3": [8355.63, 9641.72, 9521.80, 9190.14, 8835.33, 5998.48, 6024.12, 5589.08, 5080.44, 4613.14, 4807.50, 5047.35, 5228.48],
        "INV_OLE4": [3992.67, 4163.61, 4945.95, 4776.55, 4510.37, 2256.41, 2314.12, 2361.41, 2408.71, 2445.99, 2481.97, 2540.32, 2598.29],
        "RD1": [0.0, 0.0, 2.23, 1.29, 3.06, 2.82, 2.25, 4.49, 2.77, 2.76, 2.79, 2.23, 4.90],
        "RD21": [12.50, 5.97, 0.87, 0.82, 0.82, 4.78, 8.29, 9.16, 10.12, 7.21, 7.94, 2.44, 14.42],
        "RD22": [9.05, 8.42, 5.02, 4.95, 4.95, 5.03, 5.06, 5.03, 5.02, 5.01, 5.02, 4.90, 5.07],
        "RD3": [22.53, 22.13, 9.30, 10.49, 11.18, 4.42, 0.0, 11.73, 3.96, 0.49, 5.68, 8.39, 13.19],
        "RD4": [4.99, 2.54, 2.47, 8.96, 2.56, 2.69, 2.65, 2.53, 2.50, 2.44, 2.35, 2.60, 2.62],
        "BU1": [0.0, 0.0, 0.0, 0.0, 0.0, 13.90, 13.31, 13.16, 0.0, 0.0, 0.0, 0.0, 0.0],
        "BU2": [14.07, 26.75, 18.89, 2.77, 2.83, 25.26, 29.50, 15.89, 18.27, 14.69, 0.0, 14.05, 2.82],
        "BU3": [0.0, 25.28, 22.07, 23.50, 36.35, 21.96, 21.32, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "BU4_1": [54.93, 58.49, 51.12, 62.05, 74.62, 34.54, 31.43, 34.11, 36.17, 35.42, 35.14, 33.84, 24.34],
        "BU4_2": [53.60, 57.19, 50.52, 45.01, 49.50, 33.83, 29.93, 33.04, 34.29, 34.38, 34.06, 33.55, 24.14],
        "FEED_ETH_A": [13.04, 13.90, 0.0, 0.0, 0.0, 10.79, 10.05, 11.30, 11.17, 10.03, 9.90, 11.81, 12.92],
        "FEED_ETH_B": [33.22, 49.19, 0.0, 0.0, 0.0, 22.78, 24.41, 18.91, 19.57, 19.45, 20.48, 19.91, 19.62],
        "FEED_ETH_C": [0.0, 5.99, 0.0, 0.0, 0.0, 6.00, 6.00, 6.02, 0.0, 0.0, 0.0, 0.0, 0.0],
        "FEED_PRO": [15.09, 15.05, 85.69, 91.58, 92.11, 45.02, 45.04, 44.97, 44.85, 44.85, 44.96, 44.95, 44.97],
        "FEED_LPG": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "PROD_OLE1": [-0.003, -0.012, 52.84, 51.58, 53.46, 54.51, 53.93, 56.02, 56.04, 56.27, 55.82, 54.30, 54.48],
        "PROD1_21": [40.12, 47.86, 3.60, 3.60, 3.63, 47.87, 44.13, 42.88, 46.13, 41.65, 49.12, 39.97, 34.98],
        "PROD1_22": [36.05, 36.83, 27.97, 33.53, 32.72, 37.37, 38.77, 37.76, 37.59, 38.44, 38.54, 30.97, 37.10],
        "PROD1_3": [99.43, 101.88, 115.14, 112.65, 114.15, 122.45, 119.55, 115.64, 118.26, 112.74, 108.83, 112.00, 115.00],
    },
}


def is_num(v: Any) -> TypeGuard[int | float]:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def classify_feed_mode(eth: float | None, pro: float | None, lpg: float | None) -> str:
    """Classify OLE2/2 feed mode per prototype7_spec.md 4.5 (Monitor!AL41, first match wins)."""
    if eth is None or pro is None or lpg is None:
        return "No data"
    if eth > 30.0 and pro < 15.0 and lpg < 15.0:
        return "Ethane"
    if eth < 25.0 and 50.0 <= pro <= 96.0:
        return "Propane"
    return "Mixed"


@dataclass
class HistoricalDataStore:
    file_name: str = field(default_factory=lambda: str(EMBEDDED_DATA["file"]))
    dates: list[str] = field(default_factory=lambda: list(EMBEDDED_DATA["dates"]))
    cols: dict[str, list[float | None]] = field(
        default_factory=lambda: {k: list(v) for k, v in EMBEDDED_DATA["cols"].items()}
    )

    def load_dataset(self, file_name: str, dates: list[str], cols: dict[str, list[float | None]]) -> None:
        self.file_name = file_name
        self.dates = list(dates)
        self.cols = {k: list(v) for k, v in cols.items()}

    def _get(self, col: str, idx: int) -> float | None:
        arr = self.cols.get(col)
        if not arr or idx < 0 or idx >= len(arr):
            return None
        v = arr[idx]
        return float(v) if is_num(v) else None

    def feed_flows(self, idx: int) -> dict[str, float | None]:
        a = self._get("FEED_ETH_A", idx)
        b = self._get("FEED_ETH_B", idx)
        c = self._get("FEED_ETH_C", idx)
        eth = (a + b - c) if (a is not None and b is not None and c is not None) else None
        pro = self._get("FEED_PRO", idx)
        lpg = self._get("FEED_LPG", idx)
        if lpg is not None and not (1.0 <= lpg <= 100.0):
            lpg = 0.0
        return {"eth": eth, "pro": pro, "lpg": lpg}

    def build_mode_table(self, mode_source: ModeSource, fallback_mode: FeedMode) -> list[dict[str, Any]]:
        last_detected: tuple[FeedMode, str] | None = None
        table: list[dict[str, Any]] = []
        for idx, d in enumerate(self.dates):
            flows = self.feed_flows(idx)
            det = classify_feed_mode(flows["eth"], flows["pro"], flows["lpg"])
            used: FeedMode
            if mode_source == "Manual":
                used = fallback_mode
                src = "Manual"
                fb_from = None
            elif det in MODES:
                used = det  # type: ignore[assignment]
                src = "Auto"
                fb_from = None
                last_detected = (used, d)
            else:
                used = last_detected[0] if last_detected else fallback_mode
                src = "Fallback (no data)" if det == "No data" else "Fallback"
                fb_from = f"last detected mode ({last_detected[1]})" if last_detected else "fallback mode"
            table.append({"date": d, **flows, "det": det, "used": used, "src": src, "fb_from": fb_from})
        return table

    def product_of(self, date: str, rd_key: str) -> float | None:
        if date not in self.dates:
            return None
        idx = self.dates.index(date)
        parts = [self._get(col, idx) for col in PROD_PARTS[rd_key]]
        if any(p is None for p in parts):
            return None
        return float(sum(p for p in parts if p is not None))

    def run_states_for(
        self,
        date: str,
        sd_threshold: float,
        overrides: dict[str, PlantRunStatus] | None = None,
    ) -> dict[str, PlantRunStatus]:
        ov = overrides or {}
        states: dict[str, PlantRunStatus] = {}
        for k in RD_KEYS:
            if k in ov:
                states[k] = ov[k]
                continue
            prod = self.product_of(date, k)
            if prod is not None and prod < sd_threshold:
                states[k] = "SD"
            else:
                states[k] = "RUN"
        return states

    def values_for(self, date: str) -> tuple[dict[str, float | None], dict[str, float | None]]:
        if date not in self.dates:
            raise KeyError(f"Date '{date}' not found in loaded dataset.")
        idx = self.dates.index(date)
        bu4_1 = self._get("BU4_1", idx)
        bu4_2 = self._get("BU4_2", idx)
        act: dict[str, float | None] = {
            "RD1": self._get("RD1", idx),
            "RD21": self._get("RD21", idx),
            "RD22": self._get("RD22", idx),
            "RD3": self._get("RD3", idx),
            "RD4": self._get("RD4", idx),
            "BU1": self._get("BU1", idx),
            "BU2": self._get("BU2", idx),
            "BU3": self._get("BU3", idx),
            "BU4": (bu4_1 - bu4_2) if (bu4_1 is not None and bu4_2 is not None) else None,
        }
        inv: dict[str, float | None] = {
            "OLE1": self._get("INV_OLE1", idx),
            "OLE2": self._get("INV_OLE2", idx),
            "OLE3": self._get("INV_OLE3", idx),
            "OLE4": self._get("INV_OLE4", idx),
        }
        return act, inv


DATA_STORE = HistoricalDataStore()
