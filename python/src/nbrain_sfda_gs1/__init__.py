"""MENA Pharmaceutical Serialization & Healthcare GS1 DataMatrix SDK.

Supports Saudi SFDA RSD (رصد), UAE MoHAP Tatmeen (تطمين), Bahrain NHRA, and GS1 Digital Link:
- GS1 MOD-10 (3-1 weighted) check-digit calculator & verifier for GTIN-8/12/13/14, GLN-13, and SSCC-18.
- State-machine decoder for raw scanner strings (with symbology prefixes ]d2, ]C1, ]Q3 and <GS> \x1d FNC1 separators)
  and human-readable bracketed strings (01)...(17)...(10)...(21)...
- GS1 YYMMDD date normalizer supporting Section 3.4.2 day '00' = last day of calendar month (leap-year aware).
- Optimal DataMatrix element string encoder (fixed-length AIs before variable-length AIs to save FNC1 bytes) + GS1 Digital Link URI.

Engineered by Eng. Nadeem Mohamed Badr El-Din (https://nadeembadr.com) at NBrain (https://nbra.in).
"""
from __future__ import annotations

import calendar
import re
from typing import Dict, Optional
from urllib.parse import quote

__all__ = [
    "gs1_check_digit",
    "verify_gs1_key",
    "normalize_gs1_date",
    "parse_gs1",
    "encode_gs1_datamatrix",
    "to_gs1_digital_link",
    "audit_pharma_pack",
]

GS = "\x1d"
SYMBOLOGY_PREFIXES = ("]d2", "]C1", "]Q3", "]e0", "]J1")
FIXED_AI_LEN = {"00": 18, "01": 14, "02": 14, "11": 6, "13": 6, "15": 6, "17": 6}
VAR_AI_MAX = {"10": 20, "21": 20, "30": 8, "240": 30, "710": 20, "711": 20, "712": 20}
AI_NAMES = {
    "00": "sscc",
    "01": "gtin",
    "02": "content_gtin",
    "11": "production_date_raw",
    "17": "expiry_date_raw",
    "10": "batch_lot",
    "21": "serial",
    "30": "var_count",
    "240": "additional_id",
}
_CSET82_RE = re.compile(r"^[!\"%&'()*+,\-./0-9:;<=>?A-Z_a-z]+$")


def gs1_check_digit(body_without_check: str) -> str:
    """Computes the GS1 MOD-10 check digit using 3-1 weights from rightmost body digit."""
    if not body_without_check or not body_without_check.isdigit():
        raise ValueError("GS1 key body must contain digits only")
    total = 0
    for idx, ch in enumerate(reversed(body_without_check)):
        weight = 3 if idx % 2 == 0 else 1
        total += int(ch) * weight
    return str((10 - (total % 10)) % 10)


def verify_gs1_key(key: str, allowed_lengths: tuple[int, ...] = (8, 12, 13, 14, 18)) -> bool:
    """Verifies length and GS1 MOD-10 check digit for GTIN-8/12/13/14, GLN-13, or SSCC-18."""
    s = str(key).strip()
    if len(s) not in allowed_lengths or not s.isdigit():
        return False
    return gs1_check_digit(s[:-1]) == s[-1]


def normalize_gs1_date(yymmdd: str) -> str:
    """Converts GS1 YYMMDD to ISO YYYY-MM-DD (handling day '00' as last day of month per GS1 Gen Spec 3.4.2)."""
    if len(yymmdd) != 6 or not yymmdd.isdigit():
        raise ValueError(f"Invalid GS1 YYMMDD date: {yymmdd!r}")
    yy = int(yymmdd[0:2])
    mm = int(yymmdd[2:4])
    dd = int(yymmdd[4:6])
    # GS1 century pivot window: 00-49 -> 2000-2049, 50-99 -> 1950-1999
    year = 2000 + yy if yy <= 49 else 1900 + yy
    if mm < 1 or mm > 12:
        raise ValueError(f"Invalid month in GS1 date: {yymmdd!r}")
    max_day = calendar.monthrange(year, mm)[1]
    day = max_day if dd == 0 else dd
    if day < 1 or day > max_day:
        raise ValueError(f"Invalid day in GS1 date: {yymmdd!r}")
    return f"{year:04d}-{mm:02d}-{day:02d}"


def _parse_bracketed(s: str) -> Dict[str, str]:
    tokens = re.findall(r"\((\d{2,4})\)", s)
    if not tokens:
        raise ValueError("Malformed bracketed GS1 string")
    ais: Dict[str, str] = {}
    pos = 0
    while pos < len(s):
        if s[pos] != "(":
            raise ValueError(f"Expected '(' at position {pos}")
        end_paren = s.find(")", pos + 1)
        if end_paren == -1:
            raise ValueError("Unclosed '(' in GS1 HRI string")
        ai = s[pos + 1:end_paren]
        next_paren = s.find("(", end_paren + 1)
        val = s[end_paren + 1:] if next_paren == -1 else s[end_paren + 1:next_paren]
        ais[ai] = val
        pos = len(s) if next_paren == -1 else next_paren
    return ais


def _parse_raw_fnc1(s: str) -> Dict[str, str]:
    ais: Dict[str, str] = {}
    i = 0
    n = len(s)
    while i < n:
        if s[i] == GS:
            i += 1
            continue
        ai2 = s[i:i + 2]
        ai3 = s[i:i + 3]
        if ai2 in FIXED_AI_LEN:
            length = FIXED_AI_LEN[ai2]
            val = s[i + 2:i + 2 + length]
            if len(val) != length:
                raise ValueError(f"Truncated fixed AI ({ai2})")
            ais[ai2] = val
            i += 2 + length
        elif ai2 in VAR_AI_MAX:
            max_len = VAR_AI_MAX[ai2]
            gs_pos = s.find(GS, i + 2)
            end = n if gs_pos == -1 else gs_pos
            val = s[i + 2:end]
            if not (1 <= len(val) <= max_len):
                raise ValueError(f"Variable AI ({ai2}) length {len(val)} out of bounds 1..{max_len}")
            ais[ai2] = val
            i = end + (1 if gs_pos != -1 else 0)
        elif ai3 in VAR_AI_MAX:
            max_len = VAR_AI_MAX[ai3]
            gs_pos = s.find(GS, i + 3)
            end = n if gs_pos == -1 else gs_pos
            val = s[i + 3:end]
            if not (1 <= len(val) <= max_len):
                raise ValueError(f"Variable AI ({ai3}) length {len(val)} out of bounds 1..{max_len}")
            ais[ai3] = val
            i = end + (1 if gs_pos != -1 else 0)
        else:
            raise ValueError(f"Unsupported or misaligned GS1 AI at offset {i}: {s[i:i+4]!r}")
    return ais


def parse_gs1(payload: str) -> dict:
    """Parses raw FNC1 or bracketed HRI GS1 barcode strings into normalized structured fields."""
    raw = str(payload).strip()
    symbology: Optional[str] = None
    for pfx in SYMBOLOGY_PREFIXES:
        if raw.startswith(pfx):
            symbology = pfx
            raw = raw[len(pfx):]
            break
    while raw.startswith(GS):
        raw = raw[1:]
    if not raw:
        raise ValueError("Empty GS1 payload")

    ais = _parse_bracketed(raw) if raw.startswith("(") else _parse_raw_fnc1(raw)
    result: dict = {"symbology": symbology, "ais": ais}
    for ai, key in AI_NAMES.items():
        if ai in ais:
            result[key] = ais[ai]
    if "gtin" in result:
        result["gtin_valid"] = verify_gs1_key(result["gtin"], (14,))
    if "sscc" in result:
        result["sscc_valid"] = verify_gs1_key(result["sscc"], (18,))
    if "expiry_date_raw" in result:
        result["expiry_date"] = normalize_gs1_date(result["expiry_date_raw"])
    if "production_date_raw" in result:
        result["production_date"] = normalize_gs1_date(result["production_date_raw"])
    return result


def encode_gs1_datamatrix(gtin: str, expiry_yymmdd: str, batch_lot: str, serial: str, include_symbology: bool = False) -> dict:
    """Encodes the 4-pillar pharmaceutical pack (01 + 17 + 10 + <GS> + 21) with optimal AI ordering."""
    g = str(gtin).strip().zfill(14)
    if not verify_gs1_key(g, (14,)):
        raise ValueError(f"Invalid GTIN-14 check digit: {g}")
    iso_exp = normalize_gs1_date(expiry_yymmdd)
    lot = str(batch_lot).strip()
    ser = str(serial).strip()
    if not (1 <= len(lot) <= 20) or not _CSET82_RE.match(lot):
        raise ValueError("Batch/Lot (AI 10) must be 1..20 GS1 CSET-82 characters")
    if not (1 <= len(ser) <= 20) or not _CSET82_RE.match(ser):
        raise ValueError("Serial (AI 21) must be 1..20 GS1 CSET-82 characters")

    # Placing fixed-length 01 and 17 first saves 2 FNC1 bytes; only 1 <GS> needed between 10 and 21!
    prefix = "]d2" if include_symbology else ""
    element_string = f"{prefix}01{g}17{expiry_yymmdd}10{lot}{GS}21{ser}"
    hri = f"(01){g}(17){expiry_yymmdd}(10){lot}(21){ser}"
    return {
        "element_string": element_string,
        "hri": hri,
        "digital_link": to_gs1_digital_link(g, batch_lot=lot, serial=ser, expiry_yymmdd=expiry_yymmdd),
        "expiry_date": iso_exp,
    }


def to_gs1_digital_link(gtin: str, batch_lot: str = "", serial: str = "", expiry_yymmdd: str = "", domain: str = "https://id.gs1.org") -> str:
    """Builds a W3C/GS1 Digital Link 1.1 URI for pharmaceutical pack verification."""
    g = str(gtin).strip().zfill(14)
    if not verify_gs1_key(g, (14,)):
        raise ValueError(f"Invalid GTIN-14: {g}")
    path = f"{domain.rstrip('/')}/01/{g}"
    if batch_lot:
        path += f"/10/{quote(batch_lot, safe='')}"
    if serial:
        path += f"/21/{quote(serial, safe='')}"
    if expiry_yymmdd:
        normalize_gs1_date(expiry_yymmdd)
        path += f"?17={expiry_yymmdd}"
    return path


def audit_pharma_pack(payload: str, authority: str = "SFDA_RSD", reference_date: str = "2026-12-06") -> dict:
    """Validates a pharmaceutical DataMatrix against Saudi SFDA RSD, UAE Tatmeen, or Bahrain NHRA rules."""
    auth = authority.upper()
    if auth not in ("SFDA_RSD", "UAE_TATMEEN", "BH_NHRA"):
        raise ValueError(f"Unsupported authority: {authority}")
    parsed = parse_gs1(payload)
    errors = []
    if "sscc" in parsed and "gtin" not in parsed:
        if not parsed.get("sscc_valid"):
            errors.append("INVALID_SSCC_CHECK_DIGIT")
        return {"authority": auth, "level": "LOGISTICS_SSCC", "compliant": len(errors) == 0, "errors": errors, "parsed": parsed}

    for field, code in (("gtin", "MISSING_AI_01_GTIN"), ("expiry_date", "MISSING_AI_17_EXPIRY"),
                        ("batch_lot", "MISSING_AI_10_BATCH"), ("serial", "MISSING_AI_21_SERIAL")):
        if field not in parsed:
            errors.append(code)
    if "gtin" in parsed and not parsed.get("gtin_valid"):
        errors.append("INVALID_GTIN14_CHECK_DIGIT")
    if "expiry_date" in parsed and parsed["expiry_date"] < reference_date:
        errors.append("EXPIRED_PACK")
    for k, code in (("batch_lot", "INVALID_CSET82_BATCH"), ("serial", "INVALID_CSET82_SERIAL")):
        if k in parsed and not _CSET82_RE.match(parsed[k]):
            errors.append(code)
    return {"authority": auth, "level": "SALEABLE_UNIT", "compliant": len(errors) == 0, "errors": errors, "parsed": parsed}
