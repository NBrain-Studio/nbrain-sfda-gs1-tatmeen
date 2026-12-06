const assert = require("assert");
const path = require("path");
const G = require("./nbrain-sfda-gs1.js");
const vectors = require(path.join(__dirname, "..", "tests", "golden_vectors.json"));
for (const v of vectors) {
  const enc = G.encodeGs1Datamatrix(v.gtin14, v.expiry_yymmdd, v.lot, v.serial, true);
  assert.strictEqual(enc.element_string, v.element_string);
  assert.strictEqual(enc.hri, v.hri);
  assert.strictEqual(enc.digital_link, v.digital_link);
  assert.strictEqual(enc.expiry_date, v.expiry_date);
  const aud = G.auditPharmaPack(v.element_string, "SFDA_RSD", "2026-12-06");
  assert.strictEqual(aud.compliant, v.compliant_on_2026_12_06);
  assert.deepStrictEqual(aud.errors, v.errors);
  assert.strictEqual(G.parseGs1(v.hri).serial, v.serial);
}
console.log("GS1_JS_PARITY_OK", vectors.length);
