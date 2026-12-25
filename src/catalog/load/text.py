"""Fixed text conversion for business values."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

EXCEL_EPOCH = datetime(1899, 12, 30)


def excel_serial_to_datetime(value: float) -> datetime:
    return EXCEL_EPOCH + timedelta(days=float(value))


def to_text(value: object, *, trim: bool, as_date: bool = False) -> str:
    if value is None:
        return ""
    if as_date and isinstance(value, (int, float)) and not isinstance(value, bool):
        value = excel_serial_to_datetime(float(value))
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            text = value.strftime("%Y-%m-%d")
        else:
            text = value.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(value, date):
        text = value.strftime("%Y-%m-%d")
    elif isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, int):
        text = str(value)
    elif isinstance(value, float):
        text = str(int(value)) if value.is_integer() else str(value)
    elif isinstance(value, Decimal):
        text = str(int(value)) if value == value.to_integral_value() else str(value)
    else:
        text = str(value)
    if trim:
        return text.strip()
    return text


def normalize_header(name: str, *, trim: bool) -> str:
    text = "" if name is None else str(name)
    if trim:
        return text.strip().casefold()
    return text
