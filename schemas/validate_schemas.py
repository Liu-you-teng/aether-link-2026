#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_schemas.py — Schema 自我檢查：每份 Schema 本身合法，且「正例必過、反例必擋」。
 
執行：python3 schemas/validate_schemas.py
"""
import json
import os
import sys
 
from jsonschema import Draft202012Validator
 
HERE = os.path.dirname(os.path.abspath(__file__))
 
 
def load(name):
    with open(os.path.join(HERE, name + ".json"), encoding="utf-8") as f:
        return json.load(f)
 
 
OBS_SAR = {"schema": "oracle_observation.v1", "obs_id": "s1-TW-02390-12156", "modality": "sar",
           "source_id": "S1A", "t_s": 1783108800, "cell_id": "TW-02390-12156",
           "change_vec": [-1.9, -4.1], "change_cov": [[0.2025, 0.081], [0.081, 0.36]],
           "quality": {"valid": True, "incidence_deg": 39.0}}
OBS_HB = {"schema": "oracle_observation.v1", "obs_id": "hb-A-001-60", "modality": "bts_heartbeat",
          "source_id": "BTS-A-001", "t_s": 1783036800, "cell_id": "TW-02399-12160",
          "feature": {"name": "heartbeat_gap_s", "value": 900.0, "sigma": 60.0},
          "quality": {"valid": True}}
 
CASES = [
    # (schema, 文件, 應該通過?, 說明)
    ("oracle_observation.v1", OBS_SAR, True, "SAR 雙極化變化觀測"),
    ("oracle_observation.v1", OBS_HB, True, "基地台心跳觀測"),
    ("oracle_observation.v1", {**OBS_HB, "modality": "telepathy"}, False, "未知觀測模態"),
    ("oracle_observation.v1", {k: v for k, v in OBS_HB.items() if k != "feature"}, False, "缺少任何觀測內容"),
    ("oracle_observation.v1", {**OBS_HB, "true_pos_xy_m": [1, 2]}, False, "夾帶真值欄位（真值隔離）"),
    ("oracle_observation.v1", {**OBS_HB, "cell_id": "TW-2399-12160"}, False, "網格格式錯誤"),
    ("dec_certificate.v1", {"schema": "dec_certificate.v1", "cell_id": "TW-02390-12156", "epoch": 30,
                            "state": "CONFIRMED", "k_required": 2, "k_passed": 2,
                            "obs_commitment": "7364083240477549487670914996436477433189612828320102173361853908867259303028",
                            "evidence": [{"modality": "sar", "obs_id": "s1-TW-02390-12156",
                                          "statistic": 51.03, "threshold": 13.8155, "pass": True, "tier": "arbiter"}]},
     True, "紅燈證書"),
    ("dec_certificate.v1", {"schema": "dec_certificate.v1", "cell_id": "TW-02390-12156", "epoch": 30,
                            "state": "CONFIRMED", "k_required": 2, "k_passed": 2, "evidence": [],
                            "obs_commitment": 7.36e75}, False, "承諾值用浮點數（會丟失精度）"),
    ("capacity_commitment.v1", {"schema": "capacity_commitment.v1", "provider": "A", "cell_id": "TW-02390-12156",
                                "capacity_mbps": 200, "window": {"start_s": 0, "end_s": 2592000},
                                "premium_ntd_per_mbps_month": 35, "bond_ntd": 500000}, True, "容量承諾"),
    ("capacity_commitment.v1", {"schema": "capacity_commitment.v1", "provider": "A", "cell_id": "TW-02390-12156",
                                "capacity_mbps": 0, "window": {"start_s": 0, "end_s": 1},
                                "premium_ntd_per_mbps_month": 35, "bond_ntd": 1}, False, "零容量承諾"),
    ("service_receipt.v1", {"schema": "service_receipt.v1", "seq": 0, "host": "A", "home": "B",
                            "subscriber_ref": "0xab12", "cell_id": "TW-02390-12156", "t_start_s": 1, "t_end_s": 61,
                            "bytes": 1048576, "prev_hash": "0x00", "host_sig": "0xdeadbeef"}, True, "服務收據"),
    ("service_receipt.v1", {"schema": "service_receipt.v1", "seq": 0, "host": "A", "home": "B",
                            "subscriber_ref": "0xab12", "cell_id": "TW-02390-12156", "t_start_s": 1, "t_end_s": 61,
                            "bytes": -5, "prev_hash": "0x00", "host_sig": "0xdeadbeef"}, False, "負流量"),
    ("location_proof_input.v1", {k: "1" for k in ["dx", "dy", "rxx", "rxy", "ryy", "salt", "tauQ",
                                                  "covFloor", "covCap", "cellKey", "epoch"]}, True, "電路輸入"),
    ("location_proof_input.v1", {**{k: "1" for k in ["dx", "dy", "rxx", "rxy", "ryy", "salt", "tauQ",
                                                     "covFloor", "covCap", "cellKey"]}, "epoch": 30}, False, "數值未轉字串"),
]
 
 
def main():
    names = sorted(f[:-5] for f in os.listdir(HERE) if f.endswith(".v1.json"))
    for n in names:
        Draft202012Validator.check_schema(load(n))
    print("[ok] %d schemas are valid Draft 2020-12" % len(names))
    bad = 0
    for name, doc, expect, desc in CASES:
        got = not list(Draft202012Validator(load(name)).iter_errors(doc))
        ok = got == expect
        bad += not ok
        print("  %-4s %-24s %-6s %s" % ("PASS" if ok else "FAIL", name, "accept" if got else "reject", desc))
    if bad:
        print("[FAIL] %d case(s) behaved unexpectedly" % bad)
        sys.exit(1)
    print("[ok] all %d accept/reject cases behave as specified" % len(CASES))
 
 
if __name__ == "__main__":
    main()