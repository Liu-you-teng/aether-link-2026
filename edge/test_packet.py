#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_packet.py — V1 證明封包的性質檢驗，並把「封包解回的證明」寫成 Solidity 夾具交給鏈上測試
 
  P1 往返一致：每一筆已接受的真實證明 → 244 B 封包 → 解回，與原 calldata 逐位元相同
  P2 曲線檢查：解回的 A、C ∈ G1、B ∈ G2 皆在曲線上
  P3 傳輸錯誤：任意翻轉 1 位元 → CRC 擋下（逐位元窮舉 244×8 次）
  P4 竄改後重算 CRC：改 x 座標 → 解壓失敗或得到另一個點（鏈上驗證必失敗，見 DECRegistry.t.sol）
  P5 大小：244 B = 2 則串接簡訊
 
執行：python3 edge/test_packet.py [results.json ...]
      預設讀取 out/cases/danas_sar_zk_batch.results.json（若有）與 out/dec/sar_change_zk_batch.results.json
輸出：contracts/test/fixtures/PacketChgFixture.sol（第一筆真實丹娜絲證明經封包往返後的 calldata）
      out/edge/packet_example.hex
"""
import json
import os
import struct
import sys
import zlib
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import proof_packet as pp  # noqa: E402
 
DEFAULTS = ["out/cases/danas_sar_zk_batch.results.json", "out/dec/sar_change_zk_batch.results.json"]
FIXTURE = """// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
// 自動產生：python3 edge/test_packet.py（來源 {src}，案例 {case}）— 請勿手改
// 這組證明經過「244 B 封包 → 解壓」往返，用來證明鏈上驗證不受壓縮影響
library PacketChgFixture {{
    bytes internal constant PACKET = hex"{hex}";
 
    function proof() internal pure returns (uint256[2] memory pA, uint256[2][2] memory pB, uint256[2] memory pC, uint256[3] memory pub) {{
        pA = [uint256({a0}), uint256({a1})];
        pB = [[uint256({b00}), uint256({b01})], [uint256({b10}), uint256({b11})]];
        pC = [uint256({c0}), uint256({c1})];
        pub = [uint256({p0}), uint256({p1}), uint256({p2})];
    }}
}}
"""
 
 
def check(name, ok, detail):
    print("%s %-46s %s" % ("[ok]  " if ok else "[FAIL]", name, detail))
    return ok
 
 
def main():
    paths = sys.argv[1:] or [os.path.join(ROOT, p) for p in DEFAULTS if os.path.exists(os.path.join(ROOT, p))]
    cases = []
    for p in paths:
        for r in json.load(open(p, encoding="utf-8")):
            if str(r.get("accepted")) == "True" and r.get("calldata"):
                cases.append((os.path.relpath(p, ROOT), r["id"], r["calldata"]))
    if not cases:
        sys.exit("找不到已接受的證明（先跑 zk/run_batch.py）")
    res = []
    rt_ok = curve_ok = True
    first = None
    for src, cid, cd in cases:
        A, B, C, pub = pp.from_calldata(cd)
        pkt = pp.encode("change_evidence", A, B, C, pub)
        d = pp.decode(pkt)
        rt_ok &= (d["A"], d["B"], d["C"], d["pub"]) == (A, B, C, pub)
        curve_ok &= pp.g1_on_curve(*d["A"]) and pp.g1_on_curve(*d["C"]) and pp.g2_on_curve(*d["B"])
        if first is None:
            first = (src, cid, pkt, d)
    res.append(check("P1 往返一致（逐位元）", rt_ok, "%d 筆真實證明，來源 %s" % (len(cases), sorted({c[0] for c in cases}))))
    res.append(check("P2 解回的點在曲線上", curve_ok, "G1 × 2、G2 × 1"))
    src, cid, pkt, d = first
    caught = 0
    for i in range(len(pkt) * 8):
        bad = bytearray(pkt); bad[i // 8] ^= 1 << (i % 8)
        try:
            pp.decode(bytes(bad))
        except pp.PacketError:
            caught += 1
    res.append(check("P3 任一位元翻轉被 CRC 擋下", caught == len(pkt) * 8, "%d / %d" % (caught, len(pkt) * 8)))
    outcomes = {"解壓失敗": 0, "另一個合法點": 0}
    same = 0
    for j in range(64):
        body = bytearray(pkt[:-4]); body[78 - (j % 8)] ^= 1 << (j // 8)          # 改 A 的 x 座標低位
        forged = bytes(body) + struct.pack(">I", zlib.crc32(bytes(body)) & 0xFFFFFFFF)
        try:
            same += pp.decode(forged)["A"] == d["A"]
            outcomes["另一個合法點"] += 1
        except pp.PacketError:
            outcomes["解壓失敗"] += 1
    res.append(check("P4 竄改並重算 CRC → 無法還原原證明", same == 0,
                     "64 次：%s（後者交給鏈上驗證拒絕，見 DECRegistry.t.sol）" % outcomes))
    res.append(check("P5 大小", len(pkt) == pp.SIZE == 244 and pp.sms_segments() == 2,
                     "%d B = %d 則串接簡訊（每則 %d B）；未壓縮需 %d B" % (len(pkt), pp.sms_segments(), pp.SMS_PAYLOAD, 2 + 5 + 8 + 32 + 256 + 65 + 4)))
    a, b, c, p = pp.to_calldata_ints(d["A"], d["B"], d["C"], d["pub"])
    dst = os.path.join(ROOT, "contracts", "test", "fixtures", "PacketChgFixture.sol")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(FIXTURE.format(src=src, case=cid, hex=pkt.hex(), a0=a[0], a1=a[1], b00=b[0][0], b01=b[0][1],
                               b10=b[1][0], b11=b[1][1], c0=c[0], c1=c[1], p0=p[0], p1=p[1], p2=p[2]))
    os.makedirs(os.path.join(ROOT, "out", "edge"), exist_ok=True)
    with open(os.path.join(ROOT, "out", "edge", "packet_example.hex"), "w") as f:
        f.write(pkt.hex() + "\n")
    print("夾具：%s（案例 %s）；封包範例：out/edge/packet_example.hex" % (os.path.relpath(dst, ROOT), cid))
    print("\n%d/%d 通過" % (sum(res), len(res)))
    return 0 if all(res) else 1
 
 
if __name__ == "__main__":
    sys.exit(main())