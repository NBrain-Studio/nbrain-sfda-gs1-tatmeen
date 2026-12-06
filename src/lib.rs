//! Zero-dependency MENA Pharmaceutical GS1 DataMatrix Serialization SDK
//! (Saudi SFDA RSD, UAE MoHAP Tatmeen, Bahrain NHRA, SSCC-18).
//! Engineered by Eng. Nadeem Mohamed Badr El-Din (https://nadeembadr.com) at NBrain (https://nbra.in).

use std::collections::BTreeMap;

pub const GS: char = '\x1d';

pub fn gs1_check_digit(body: &str) -> Result<char, &'static str> {
    if body.is_empty() || !body.bytes().all(|b| b.is_ascii_digit()) {
        return Err("GS1 key body must contain digits only");
    }
    let mut total: u32 = 0;
    for (idx, b) in body.bytes().rev().enumerate() {
        let weight = if idx % 2 == 0 { 3 } else { 1 };
        total += ((b - b'0') as u32) * weight;
    }
    let cd = (10 - (total % 10)) % 10;
    Ok((b'0' + cd as u8) as char)
}

pub fn verify_gs1_key(key: &str, allowed_lengths: &[usize]) -> bool {
    let s = key.trim();
    if !allowed_lengths.contains(&s.len()) || !s.bytes().all(|b| b.is_ascii_digit()) {
        return false;
    }
    match gs1_check_digit(&s[..s.len() - 1]) {
        Ok(cd) => s.ends_with(cd),
        Err(_) => false,
    }
}

fn is_leap(year: u32) -> bool {
    (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0)
}

pub fn normalize_gs1_date(yymmdd: &str) -> Result<String, &'static str> {
    if yymmdd.len() != 6 || !yymmdd.bytes().all(|b| b.is_ascii_digit()) {
        return Err("Invalid GS1 YYMMDD date");
    }
    let yy: u32 = yymmdd[0..2].parse().map_err(|_| "bad yy")?;
    let mm: u32 = yymmdd[2..4].parse().map_err(|_| "bad mm")?;
    let dd: u32 = yymmdd[4..6].parse().map_err(|_| "bad dd")?;
    let year = if yy <= 49 { 2000 + yy } else { 1900 + yy };
    let max_day = match mm {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if is_leap(year) { 29 } else { 28 },
        _ => return Err("Invalid month"),
    };
    let day = if dd == 0 { max_day } else { dd };
    if day < 1 || day > max_day {
        return Err("Invalid day");
    }
    Ok(format!("{:04}-{:02}-{:02}", year, mm, day))
}

pub fn parse_gs1_ais(payload: &str) -> Result<BTreeMap<String, String>, &'static str> {
    let mut raw = payload.trim();
    for pfx in ["]d2", "]C1", "]Q3", "]e0", "]J1"] {
        if let Some(rest) = raw.strip_prefix(pfx) {
            raw = rest;
            break;
        }
    }
    raw = raw.trim_start_matches(GS);
    if raw.is_empty() {
        return Err("Empty GS1 payload");
    }
    let mut ais = BTreeMap::new();
    if raw.starts_with('(') {
        let mut pos = 0;
        let bytes = raw.as_bytes();
        while pos < bytes.len() {
            if bytes[pos] != b'(' {
                return Err("Expected '('");
            }
            let close = raw[pos + 1..].find(')').ok_or("Unclosed '('")? + pos + 1;
            let ai = &raw[pos + 1..close];
            let next = raw[close + 1..].find('(').map(|k| k + close + 1).unwrap_or(raw.len());
            ais.insert(ai.to_string(), raw[close + 1..next].to_string());
            pos = next;
        }
        return Ok(ais);
    }

    let mut i = 0;
    while i < raw.len() {
        if raw[i..].starts_with(GS) {
            i += GS.len_utf8();
            continue;
        }
        let ai2 = if i + 2 <= raw.len() { &raw[i..i + 2] } else { return Err("Truncated AI"); };
        let fixed_len = match ai2 {
            "00" => Some(18usize),
            "01" | "02" => Some(14),
            "11" | "13" | "15" | "17" => Some(6),
            _ => None,
        };
        if let Some(len) = fixed_len {
            if i + 2 + len > raw.len() {
                return Err("Truncated fixed AI");
            }
            ais.insert(ai2.to_string(), raw[i + 2..i + 2 + len].to_string());
            i += 2 + len;
            continue;
        }
        let var_max = match ai2 {
            "10" | "21" => Some((2usize, 20usize)),
            "30" => Some((2, 8)),
            _ => {
                if i + 3 <= raw.len() {
                    match &raw[i..i + 3] {
                        "240" => Some((3, 30)),
                        "710" | "711" | "712" => Some((3, 20)),
                        _ => None,
                    }
                } else {
                    None
                }
            }
        };
        if let Some((ai_len, max_len)) = var_max {
            let ai = &raw[i..i + ai_len];
            let rest = &raw[i + ai_len..];
            let (val, step) = match rest.find(GS) {
                Some(p) => (&rest[..p], ai_len + p + GS.len_utf8()),
                None => (rest, ai_len + rest.len()),
            };
            if val.is_empty() || val.len() > max_len {
                return Err("Variable AI out of bounds");
            }
            ais.insert(ai.to_string(), val.to_string());
            i += step;
        } else {
            return Err("Unsupported AI");
        }
    }
    Ok(ais)
}

pub fn encode_gs1_datamatrix(gtin14: &str, expiry_yymmdd: &str, batch_lot: &str, serial: &str) -> Result<String, &'static str> {
    if !verify_gs1_key(gtin14, &[14]) {
        return Err("Invalid GTIN-14 check digit");
    }
    normalize_gs1_date(expiry_yymmdd)?;
    if batch_lot.is_empty() || batch_lot.len() > 20 || serial.is_empty() || serial.len() > 20 {
        return Err("Batch/serial length out of bounds");
    }
    Ok(format!("01{}17{}10{}{GS}21{}", gtin14, expiry_yymmdd, batch_lot, serial))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_saudi_sfda_rsd_and_tatmeen_vectors() {
        let gtin_body = "0628100000123";
        let cd = gs1_check_digit(gtin_body).unwrap();
        let gtin = format!("{}{}", gtin_body, cd);
        assert!(verify_gs1_key(&gtin, &[14]));

        let dm = encode_gs1_datamatrix(&gtin, "280200", "LOT-RYD-09", "SN99887766").unwrap();
        let ais = parse_gs1_ais(&format!("]d2{}", dm)).unwrap();
        assert_eq!(ais.get("01").unwrap(), &gtin);
        assert_eq!(ais.get("10").unwrap(), "LOT-RYD-09");
        assert_eq!(ais.get("21").unwrap(), "SN99887766");
        assert_eq!(normalize_gs1_date(ais.get("17").unwrap()).unwrap(), "2028-02-29");

        // Variable AI 10 placed before fixed AI 17 with <GS>
        let non_optimal = format!("01{}10BATCH42\x1d1727123121SER001", gtin);
        let ais2 = parse_gs1_ais(&non_optimal).unwrap();
        assert_eq!(ais2.get("10").unwrap(), "BATCH42");
        assert_eq!(ais2.get("17").unwrap(), "271231");
        assert_eq!(ais2.get("21").unwrap(), "SER001");
    }
}
