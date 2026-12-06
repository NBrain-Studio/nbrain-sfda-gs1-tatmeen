/*! nbrain-sfda-gs1 v1.0.0 | MIT | NBrain (https://nbra.in) & Eng. Nadeem Mohamed Badr El-Din */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.NBrainSfdaGs1 = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const GS = "\x1d";
  const SYMBOLOGY_PREFIXES = ["]d2", "]C1", "]Q3", "]e0", "]J1"];
  const FIXED_AI_LEN = { "00": 18, "01": 14, "02": 14, "11": 6, "13": 6, "15": 6, "17": 6 };
  const VAR_AI_MAX = { "10": 20, "21": 20, "30": 8, "240": 30, "710": 20, "711": 20, "712": 20 };
  const CSET82_RE = /^[!"%&'()*+,\-./0-9:;<=>?A-Z_a-z]+$/;

  function gs1CheckDigit(body) {
    const s = String(body);
    if (!/^\d+$/.test(s)) throw new Error("GS1 key body must contain digits only");
    let total = 0;
    for (let idx = 0; idx < s.length; idx++) {
      const ch = s.charCodeAt(s.length - 1 - idx) - 48;
      total += ch * (idx % 2 === 0 ? 3 : 1);
    }
    return String((10 - (total % 10)) % 10);
  }

  function verifyGs1Key(key, allowedLengths = [8, 12, 13, 14, 18]) {
    const s = String(key).trim();
    if (!allowedLengths.includes(s.length) || !/^\d+$/.test(s)) return false;
    return gs1CheckDigit(s.slice(0, -1)) === s.slice(-1);
  }

  function daysInMonth(year, mm) {
    return new Date(Date.UTC(year, mm, 0)).getUTCDate();
  }

  function normalizeGs1Date(yymmdd) {
    const s = String(yymmdd);
    if (!/^\d{6}$/.test(s)) throw new Error("Invalid GS1 YYMMDD date: " + s);
    const yy = parseInt(s.slice(0, 2), 10);
    const mm = parseInt(s.slice(2, 4), 10);
    const dd = parseInt(s.slice(4, 6), 10);
    const year = yy <= 49 ? 2000 + yy : 1900 + yy;
    if (mm < 1 || mm > 12) throw new Error("Invalid month in GS1 date: " + s);
    const maxDay = daysInMonth(year, mm);
    const day = dd === 0 ? maxDay : dd;
    if (day < 1 || day > maxDay) throw new Error("Invalid day in GS1 date: " + s);
    return String(year).padStart(4, "0") + "-" + String(mm).padStart(2, "0") + "-" + String(day).padStart(2, "0");
  }

  function parseBracketed(s) {
    const ais = {};
    let pos = 0;
    while (pos < s.length) {
      if (s[pos] !== "(") throw new Error("Expected '(' at " + pos);
      const endParen = s.indexOf(")", pos + 1);
      if (endParen === -1) throw new Error("Unclosed '('");
      const ai = s.slice(pos + 1, endParen);
      const nextParen = s.indexOf("(", endParen + 1);
      ais[ai] = nextParen === -1 ? s.slice(endParen + 1) : s.slice(endParen + 1, nextParen);
      pos = nextParen === -1 ? s.length : nextParen;
    }
    return ais;
  }

  function parseRawFnc1(s) {
    const ais = {};
    let i = 0;
    while (i < s.length) {
      if (s[i] === GS) { i++; continue; }
      const ai2 = s.slice(i, i + 2);
      const ai3 = s.slice(i, i + 3);
      if (Object.prototype.hasOwnProperty.call(FIXED_AI_LEN, ai2)) {
        const len = FIXED_AI_LEN[ai2];
        const val = s.slice(i + 2, i + 2 + len);
        if (val.length !== len) throw new Error("Truncated fixed AI " + ai2);
        ais[ai2] = val;
        i += 2 + len;
      } else if (Object.prototype.hasOwnProperty.call(VAR_AI_MAX, ai2)) {
        const gsPos = s.indexOf(GS, i + 2);
        const end = gsPos === -1 ? s.length : gsPos;
        const val = s.slice(i + 2, end);
        if (val.length < 1 || val.length > VAR_AI_MAX[ai2]) throw new Error("Out of bounds AI " + ai2);
        ais[ai2] = val;
        i = end + (gsPos === -1 ? 0 : 1);
      } else if (Object.prototype.hasOwnProperty.call(VAR_AI_MAX, ai3)) {
        const gsPos = s.indexOf(GS, i + 3);
        const end = gsPos === -1 ? s.length : gsPos;
        const val = s.slice(i + 3, end);
        if (val.length < 1 || val.length > VAR_AI_MAX[ai3]) throw new Error("Out of bounds AI " + ai3);
        ais[ai3] = val;
        i = end + (gsPos === -1 ? 0 : 1);
      } else {
        throw new Error("Unsupported AI at " + i);
      }
    }
    return ais;
  }

  function parseGs1(payload) {
    let raw = String(payload).trim();
    let symbology = null;
    for (const pfx of SYMBOLOGY_PREFIXES) {
      if (raw.startsWith(pfx)) { symbology = pfx; raw = raw.slice(pfx.length); break; }
    }
    while (raw.startsWith(GS)) raw = raw.slice(1);
    if (!raw) throw new Error("Empty GS1 payload");
    const ais = raw.startsWith("(") ? parseBracketed(raw) : parseRawFnc1(raw);
    const out = { symbology, ais };
    const map = { "00": "sscc", "01": "gtin", "02": "content_gtin", "11": "production_date_raw", "17": "expiry_date_raw", "10": "batch_lot", "21": "serial", "30": "var_count", "240": "additional_id" };
    for (const [ai, k] of Object.entries(map)) if (ais[ai] !== undefined) out[k] = ais[ai];
    if (out.gtin !== undefined) out.gtin_valid = verifyGs1Key(out.gtin, [14]);
    if (out.sscc !== undefined) out.sscc_valid = verifyGs1Key(out.sscc, [18]);
    if (out.expiry_date_raw !== undefined) out.expiry_date = normalizeGs1Date(out.expiry_date_raw);
    if (out.production_date_raw !== undefined) out.production_date = normalizeGs1Date(out.production_date_raw);
    return out;
  }

  function toGs1DigitalLink(gtin, batchLot = "", serial = "", expiryYymmdd = "", domain = "https://id.gs1.org") {
    const g = String(gtin).trim().padStart(14, "0");
    if (!verifyGs1Key(g, [14])) throw new Error("Invalid GTIN-14: " + g);
    let url = domain.replace(/\/+$/, "") + "/01/" + g;
    if (batchLot) url += "/10/" + encodeURIComponent(batchLot);
    if (serial) url += "/21/" + encodeURIComponent(serial);
    if (expiryYymmdd) { normalizeGs1Date(expiryYymmdd); url += "?17=" + expiryYymmdd; }
    return url;
  }

  function encodeGs1Datamatrix(gtin, expiryYymmdd, batchLot, serial, includeSymbology = false) {
    const g = String(gtin).trim().padStart(14, "0");
    if (!verifyGs1Key(g, [14])) throw new Error("Invalid GTIN-14: " + g);
    const isoExp = normalizeGs1Date(expiryYymmdd);
    const lot = String(batchLot).trim();
    const ser = String(serial).trim();
    if (!lot || lot.length > 20 || !CSET82_RE.test(lot)) throw new Error("Invalid AI 10 lot");
    if (!ser || ser.length > 20 || !CSET82_RE.test(ser)) throw new Error("Invalid AI 21 serial");
    const pfx = includeSymbology ? "]d2" : "";
    return {
      element_string: pfx + "01" + g + "17" + expiryYymmdd + "10" + lot + GS + "21" + ser,
      hri: "(01)" + g + "(17)" + expiryYymmdd + "(10)" + lot + "(21)" + ser,
      digital_link: toGs1DigitalLink(g, lot, ser, expiryYymmdd),
      expiry_date: isoExp
    };
  }

  function auditPharmaPack(payload, authority = "SFDA_RSD", referenceDate = "2026-12-06") {
    const auth = String(authority).toUpperCase();
    if (!["SFDA_RSD", "UAE_TATMEEN", "BH_NHRA"].includes(auth)) throw new Error("Unsupported authority");
    const parsed = parseGs1(payload);
    const errors = [];
    if (parsed.sscc && !parsed.gtin) {
      if (!parsed.sscc_valid) errors.push("INVALID_SSCC_CHECK_DIGIT");
      return { authority: auth, level: "LOGISTICS_SSCC", compliant: errors.length === 0, errors, parsed };
    }
    if (!parsed.gtin) errors.push("MISSING_AI_01_GTIN");
    if (!parsed.expiry_date) errors.push("MISSING_AI_17_EXPIRY");
    if (!parsed.batch_lot) errors.push("MISSING_AI_10_BATCH");
    if (!parsed.serial) errors.push("MISSING_AI_21_SERIAL");
    if (parsed.gtin && !parsed.gtin_valid) errors.push("INVALID_GTIN14_CHECK_DIGIT");
    if (parsed.expiry_date && parsed.expiry_date < referenceDate) errors.push("EXPIRED_PACK");
    if (parsed.batch_lot && !CSET82_RE.test(parsed.batch_lot)) errors.push("INVALID_CSET82_BATCH");
    if (parsed.serial && !CSET82_RE.test(parsed.serial)) errors.push("INVALID_CSET82_SERIAL");
    return { authority: auth, level: "SALEABLE_UNIT", compliant: errors.length === 0, errors, parsed };
  }

  return { gs1CheckDigit, verifyGs1Key, normalizeGs1Date, parseGs1, encodeGs1Datamatrix, toGs1DigitalLink, auditPharmaPack };
});
