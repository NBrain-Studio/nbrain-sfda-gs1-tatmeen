import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nbrain_sfda_gs1 import audit_pharma_pack, encode_gs1_datamatrix, gs1_check_digit, parse_gs1, verify_gs1_key

class TestSfdaGs1(unittest.TestCase):
    def test_golden_vectors(self):
        vectors = json.loads((Path(__file__).resolve().parents[2] / "tests" / "golden_vectors.json").read_text(encoding="utf-8"))
        for v in vectors:
            enc = encode_gs1_datamatrix(v["gtin14"], v["expiry_yymmdd"], v["lot"], v["serial"], include_symbology=True)
            self.assertEqual(enc["element_string"], v["element_string"])
            self.assertEqual(enc["digital_link"], v["digital_link"])
            self.assertEqual(enc["expiry_date"], v["expiry_date"])
            aud = audit_pharma_pack(v["element_string"], "SFDA_RSD", "2026-12-06")
            self.assertEqual(aud["compliant"], v["compliant_on_2026_12_06"])
            self.assertEqual(parse_gs1(v["hri"])["serial"], v["serial"])

    def test_sscc18_logistics(self):
        body17 = "36281000009876543"
        sscc = body17 + gs1_check_digit(body17)
        self.assertTrue(verify_gs1_key(sscc, (18,)))
        aud = audit_pharma_pack("]C100" + sscc, "UAE_TATMEEN")
        self.assertTrue(aud["compliant"])
        self.assertEqual(aud["level"], "LOGISTICS_SSCC")

if __name__ == "__main__":
    unittest.main()
