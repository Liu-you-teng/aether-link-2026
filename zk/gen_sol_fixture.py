#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_sol_fixture.py — 把 S7 產生的真實 Groth16 證明轉成 Solidity 測試夾具（S8）
 
證明必須來自「你自己的」信任設定：每台電腦的 zkey 不同，驗證器合約也不同，
所以夾具一定要由本機的 S7 結果產生，不能拿別台電腦的。
 
執行：
  python3 zk/gen_sol_fixture.py zk/tests/adversarial_location.results.json honest_baseline LocFixture
輸出：contracts/test/fixtures/<LibName>.sol
"""
import json
import os
import sys
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
 
TEMPLATE = """// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
// 自動產生：python3 zk/gen_sol_fixture.py（來源 {src}，案例 {case}）— 請勿手改
library {name} {{
    function proof() internal pure returns (uint256[2] memory pA, uint256[2][2] memory pB, uint256[2] memory pC, uint256[{n}] memory pub) {{
        pA = [uint256({a0}), uint256({a1})];
        pB = [[uint256({b00}), uint256({b01})], [uint256({b10}), uint256({b11})]];
        pC = [uint256({c0}), uint256({c1})];
        pub = [{pub}];
    }}
}}
"""
 
 
def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    results_path, case, name = sys.argv[1:]
    with open(results_path, encoding="utf-8") as f:
        r = next((x for x in json.load(f) if x["id"] == case), None)
    if r is None or not r.get("accepted") or not r.get("calldata"):
        sys.exit("no accepted proof with calldata for case %r in %s" % (case, results_path))
    a, b, c, p = json.loads("[" + r["calldata"] + "]")      # snarkjs soliditycalldata 格式
    d = lambda x: str(int(x, 16))                           # noqa: E731  十六進位 → 十進位
    text = TEMPLATE.format(
        src=os.path.relpath(results_path, ROOT), case=case, name=name, n=len(p),
        a0=d(a[0]), a1=d(a[1]), b00=d(b[0][0]), b01=d(b[0][1]), b10=d(b[1][0]), b11=d(b[1][1]),
        c0=d(c[0]), c1=d(c[1]), pub=", ".join("uint256(%s)" % d(x) for x in p))
    dst = os.path.join(ROOT, "contracts", "test", "fixtures", name + ".sol")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote %s  public signals: %s" % (os.path.relpath(dst, ROOT), [d(x) for x in p]))
 
 
if __name__ == "__main__":
    main()