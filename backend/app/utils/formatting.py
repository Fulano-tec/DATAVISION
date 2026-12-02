"""Formatação de números no padrão brasileiro para textos gerados pelo sistema."""
from __future__ import annotations

import math


def fmt_number(x) -> str:
    if x is None:
        return "—"
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    if math.isnan(f) or math.isinf(f):
        return "—"
    if abs(f - round(f)) < 1e-9 and abs(f) < 1e15:
        return f"{int(round(f)):,}".replace(",", ".")
    s = f"{f:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
