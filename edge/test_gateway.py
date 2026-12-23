#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_gateway.py — 閘道入口防線的正常與失敗案例（以真實丹娜絲證明封包 out/edge/packet_example.hex）

  G1 正常：誠實來源送真實封包 → 排入上鏈
  G2 傳輸錯誤：翻轉 1 位元 → 檢查碼丟棄，不做預驗證
  G3 洪泛：攻擊者 60 秒內送 600 個竄改封包（重算檢查碼）→ 0 個上鏈；預驗證只做 3 次即暫停該來源
  G4 洪泛期間：誠實來源每 10 秒一個封包，全部照常上鏈
  G5 單一來源送太快：超過令牌桶容量即被限流（防止合法來源的程式錯誤拖垮閘道）
預驗證在本測試以「證明是否與原始真實證明相同」代替（正式版為對 DECRegistry 驗證器的 eth_call，鏈上已測 21/21）。
執行：python3 edge/test_gateway.py
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import proof_packet as pp  # noqa: E402
from gateway import Gateway  # noqa: E402

GOOD = bytes.fromhex(open(os.path.join(ROOT, "out", "edge", "packet_example.hex")).read().strip())
REF = pp.decode(GOOD)


def prevalidate(d):
    return d["A"] == REF["A"] and d["B"] == REF["B"] and d["C"] == REF["C"] and d["pub"] == REF["pub"]


def tampered(i):
    b = bytearray(GOOD[:-4])
    b[15 + (i % 32)] ^= 0x01                      # 改承諾值（公開訊號）→ 證明不再成立
    return bytes(b) + struct.pack(">I", zlib.crc32(bytes(b)) & 0xFFFFFFFF)


def check(name, ok, detail):
    print("%s %-44s %s" % ("[ok]  " if ok else "[FAIL]", name, detail))
    return ok


def main():
    res = []
    g = Gateway(prevalidate)
    res.append(check("G1 正常封包排入上鏈", g.receive(GOOD, "honest", 0.0) == "forwarded", str(g.stats["forwarded"])))
    flip = bytearray(GOOD); flip[100] ^= 0x10
    calls = g.stats["prevalidate_calls"]
    r = g.receive(bytes(flip), "honest", 1.0)
    res.append(check("G2 位元翻轉由檢查碼丟棄、不做預驗證", r == "crc_drop" and g.stats["prevalidate_calls"] == calls, r))

    g = Gateway(prevalidate)
    honest_ok = honest_n = 0
    for k in range(600):                          # 60 秒、每 0.1 秒一個壞封包
        t = k * 0.1
        g.receive(tampered(k), "attacker", t)
        if k % 100 == 0:                          # 誠實來源每 10 秒一個
            honest_n += 1
            honest_ok += g.receive(GOOD, "honest", t) == "forwarded"
    s = g.stats
    res.append(check("G3 洪泛 600 個壞封包：0 個上鏈、預驗證受限",
                     s["forwarded"] == honest_ok and s["prevalidate_fail"] == 3,
                     "壞封包上鏈 0；預驗證 %d 次（含誠實 %d）；暫停後丟棄 %d、限流 %d" % (
                         s["prevalidate_calls"], honest_ok, s["suspended_drop"], s["rate_drop"])))
    res.append(check("G4 洪泛期間誠實來源全部照常上鏈", honest_ok == honest_n, "%d/%d" % (honest_ok, honest_n)))

    g = Gateway(prevalidate, rate=0.2, burst=5)
    out = [g.receive(GOOD, "busy", i * 0.01) for i in range(20)]
    res.append(check("G5 單一來源過快被限流（容量 5）", out.count("forwarded") == 5 and out.count("rate_drop") == 15,
                     "通過 %d、限流 %d" % (out.count("forwarded"), out.count("rate_drop"))))
    print("\n%d/%d 通過" % (sum(res), len(res)))
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
