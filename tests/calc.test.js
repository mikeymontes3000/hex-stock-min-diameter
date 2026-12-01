// Checks the arithmetic in index.html against hand-worked cases.
// Run with:  node --test
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const html = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const source = /<script id="calc">([\s\S]*?)<\/script>/.exec(html)[1];
const mod = { exports: {} };
new Function("module", source)(mod);
const C = mod.exports;

const near = (actual, expected, tol = 1e-9) =>
  assert.ok(Math.abs(actual - expected) <= tol, `${actual} is not within ${tol} of ${expected}`);

test("stock diameter: 0.750 hex with 0.020 buffer is 0.9060", () => {
  const r = C.stock(0.75, 0.02);
  near(r.acrossCorners, 0.8660254, 1e-7);
  assert.equal(r.minDia.toFixed(4), "0.9060");
});

test("stock diameter: no buffer gives the across-corners size", () => {
  const r = C.stock(1, 0);
  near(r.minDia, 2 / Math.sqrt(3));
  assert.equal(r.minDia.toFixed(4), "1.1547");
});

test("stock diameter: metric, 19 mm hex with 0.5 mm buffer", () => {
  assert.equal(C.stock(19, 0.5).minDia.toFixed(3), "22.939");
});

test("next size up rounds to the next 1/16 and keeps exact sizes", () => {
  near(C.nextSizeUp(0.906, 1 / 16), 0.9375);
  near(C.nextSizeUp(1, 1 / 16), 1);
  near(C.nextSizeUp(1.0001, 1 / 16), 1.0625);
  near(C.nextSizeUp(22.939, 1), 23);
});

test("fractions are reduced", () => {
  assert.equal(C.fraction(0.9375, 16), "15/16");
  assert.equal(C.fraction(1.125, 16), "1-1/8");
  assert.equal(C.fraction(0.5, 16), "1/2");
  assert.equal(C.fraction(2, 16), "2");
});

test("typed values: decimals, fractions and mixed numbers", () => {
  assert.equal(C.parseNumber("0.750"), 0.75);
  assert.equal(C.parseNumber(".75"), 0.75);
  assert.equal(C.parseNumber("3/4"), 0.75);
  assert.equal(C.parseNumber("1 1/2"), 1.5);
  assert.equal(C.parseNumber("1-1/2"), 1.5);
  assert.equal(C.parseNumber(" 12 "), 12);
  for (const bad of ["", "abc", "1/0", "-1", "1.2.3", "1e3", ".", "0,75", "1,250"]) {
    assert.ok(Number.isNaN(C.parseNumber(bad)), `"${bad}" should not parse`);
  }
});

test("bar quantity: (T/L + blade) x qty, on 12 ft bars", () => {
  const r = C.bars(2.5, 0.125, 100, 144);
  near(r.minLength, 262.5);
  near(r.barsByLength, 262.5 / 144);
  assert.equal(r.partsPerBar, 54);
  assert.equal(r.bars, 2);
  assert.equal(r.fullBars, 1);
  assert.equal(r.lastBarParts, 46);
  near(r.dropPerBar, 144 - 54 * 2.625);
  near(r.lastBarLeftover, 144 - 46 * 2.625);
});

test("bar quantity: long parts need more bars than length alone suggests", () => {
  // 5 parts at 50.125 = 250.625 in, which is 1.74 bars by length,
  // but only 2 whole parts come out of each 144 in bar.
  const r = C.bars(50, 0.125, 5, 144);
  assert.equal(r.barsByLengthRounded, 2);
  assert.equal(r.partsPerBar, 2);
  assert.equal(r.bars, 3);
  assert.equal(r.lastBarParts, 1);
  assert.equal(r.fullBars, 2);
});

test("bar quantity: a part that divides the bar exactly is not lost to rounding", () => {
  // 1.1 + 0.1 is 1.2000000000000002 in floating point, so 144 / 1.2 comes out
  // as 119.99999999999999 and 240 parts as 2.0000000000000004 bars.
  const r = C.bars(1.1, 0.1, 240, 144);
  assert.equal(r.partsPerBar, 120);
  assert.equal(r.bars, 2);
  assert.equal(r.fullBars, 2);
  assert.equal(r.barsByLengthRounded, 2);
  near(r.dropPerBar, 0, 1e-9);
});

test("bar quantity: one part, and a part longer than the bar", () => {
  const one = C.bars(6, 0.125, 1, 144);
  assert.equal(one.bars, 1);
  assert.equal(one.fullBars, 0);
  assert.equal(one.lastBarParts, 1);
  const tooLong = C.bars(150, 0.125, 3, 144);
  assert.equal(tooLong.fits, false);
  assert.equal(tooLong.bars, undefined);
});

test("bar quantity: metric, 60 mm parts with a 3 mm blade on 3 m bars", () => {
  const r = C.bars(60, 3, 500, 3000);
  near(r.minLength, 31500);
  assert.equal(r.partsPerBar, 47);
  assert.equal(r.bars, 11);
  assert.equal(r.lastBarParts, 30);
});
