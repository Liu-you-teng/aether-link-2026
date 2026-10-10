#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_circuits.py — 由量化器的政策表（fqs.POLICIES）產生主電路（Gate v3）
 
政策參數（門檻 τ、協方差上下限）是電路的編譯期常數，唯一的真理來源是 fqs.py。
這個腳本保證 Python 量化器與電路使用完全相同的數字，避免人工抄寫出錯。
 
執行：python3 zk/gen_circuits.py
輸出：zk/circuits/location_proof.circom、zk/circuits/change_evidence.circom
"""
import os
import sys
 
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fqs  # noqa: E402
 
DESC = {
    "location_proof": "外部觀測位置證明：GNSS 自報位置與獨立雷達觀測的差向量，在合併協方差下 d² ≤ τ",
    "change_evidence": "災變證據：SAR 雙極化後向散射變化在不確定度下 d² ≥ τ（物理狀態顯著改變）",
}
 
TEMPLATE = """pragma circom 2.1.6;
// {desc}
// 自動產生：python3 zk/gen_circuits.py（{gate}，政策來源 fqs.POLICIES["{name}"]）— 請勿手改
//   MODE={MODE}  TAU_Q={TAU_Q} (τ ≈ {tau:.5f})  COV_FLOOR={COV_FLOOR}  COV_CAP={COV_CAP}
include "mahalanobis_gate.circom";
component main {{public [cellKey, epoch]}} = MahalanobisGate({MODE}, {TAU_Q}, {COV_FLOOR}, {COV_CAP});
"""
 
 
def main():
    for name in fqs.POLICIES:
        c = fqs.policy_constants(name)
        text = TEMPLATE.format(desc=DESC[name], gate=fqs.GATE_VERSION, name=name,
                               tau=c["TAU_Q"] / fqs.TAU_ONE, **c)
        path = os.path.join(HERE, "circuits", name + ".circom")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print("wrote %-40s %s" % (os.path.relpath(path, os.path.dirname(HERE)), c))
 
 
if __name__ == "__main__":
    main()