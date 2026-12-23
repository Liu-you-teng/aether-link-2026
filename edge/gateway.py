#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gateway.py — 地面閘道的入口防線（審查意見五-2：閘道代付燃料，壞封包不可拖垮正常服務）

收到一個 244 B 封包後依序：
  1. 檢查碼與格式（proof_packet.decode）：失敗直接丟棄，不做任何驗證運算
  2. 來源限流：每個觀測者位址一個令牌桶（容量 burst、每秒補 rate 枚）；沒有令牌就拒收
  3. 預驗證：以唯讀呼叫（正式版為 eth_call verifyProof，不花燃料）檢查證明；失敗記一次違規
  4. 違規累計達 strikes 次 → 該來源暫停 suspend_s 秒
  5. 通過者才排入上鏈佇列（閘道付燃料的只有這一步）
來源位址由封包內的觀測者簽章還原；本模組以 source 參數代表。
"""
import proof_packet as pp


class Gateway:
    def __init__(self, prevalidate, rate=0.2, burst=5, strikes=3, suspend_s=3600.0):
        self.prevalidate, self.rate, self.burst, self.strikes, self.suspend_s = prevalidate, rate, burst, strikes, suspend_s
        self.tokens, self.last, self.bad, self.until = {}, {}, {}, {}
        self.stats = {"forwarded": 0, "crc_drop": 0, "rate_drop": 0, "suspended_drop": 0, "prevalidate_fail": 0, "prevalidate_calls": 0}
        self.queue = []

    def _take(self, src, now):
        t = self.tokens.get(src, float(self.burst))
        t = min(float(self.burst), t + (now - self.last.get(src, now)) * self.rate)
        self.last[src] = now
        if t < 1.0:
            self.tokens[src] = t
            return False
        self.tokens[src] = t - 1.0
        return True

    def receive(self, pkt, source, now):
        """回傳處理結果字串；now 為秒。"""
        try:
            d = pp.decode(pkt)
        except pp.PacketError:
            self.stats["crc_drop"] += 1
            return "crc_drop"
        if now < self.until.get(source, -1.0):
            self.stats["suspended_drop"] += 1
            return "suspended_drop"
        if not self._take(source, now):
            self.stats["rate_drop"] += 1
            return "rate_drop"
        self.stats["prevalidate_calls"] += 1
        if not self.prevalidate(d):
            self.stats["prevalidate_fail"] += 1
            self.bad[source] = self.bad.get(source, 0) + 1
            if self.bad[source] >= self.strikes:
                self.until[source] = now + self.suspend_s
                self.bad[source] = 0
            return "prevalidate_fail"
        self.queue.append((source, d["pub"]))
        self.stats["forwarded"] += 1
        return "forwarded"
