#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_test_vectors.py — 產生電路測試向量（Gate v3）
 
輸出
  zk/inputs/loc_honest.json          誠實終端（S4 witness 測試）
  zk/inputs/loc_spoof_20m.json       偽造 20 m（S4 witness 測試，應失敗）
  zk/tests/adversarial_location.json 9 種攻擊與邊界案例（S7 批次證明）
  zk/tests/contract_fixtures_loc.json 合約測試用的兩筆真實證明輸入（S8）
 
所有向量都由量化器 fqs.py 產生；「expected_int_decision」是 Python 整數參考實作的判定，
電路的接受/拒絕必須與它完全一致。
"""
import json
import os
import sys
 
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fqs  # noqa: E402
 
P_FIELD = 21888242871839275222246405745257518010537036267025565810049981658374470495617
POL = "location_proof"
R_DEMO = [[9.5, 0.3], [0.3, 9.8]]           # GNSS 3 m 與雷達誤差合併後的協方差（m²）
CELL = fqs.cell_key("TW-02397-12160")        # 花蓮市一帶
EPOCH = 490001
SALT = 123456789
 
 
def gate_json(e, R=R_DEMO, salt=SALT, cell=CELL, epoch=EPOCH):
    g = fqs.quantize_for(POL, e, R)
    return g, g.circuit_json(salt=salt, cell_key=cell, epoch=epoch, policy=POL)
 
 
def dump(path, obj):
    full = os.path.join(HERE, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print("wrote", os.path.join("zk", path))
 
 
def main():
    # ---- S4：誠實與偽造 ----
    g_h, honest = gate_json([1.2, -0.7])
    g_s, spoof = gate_json([20.0, 0.0])
    dump("inputs/loc_honest.json", honest)
    dump("inputs/loc_spoof_20m.json", spoof)
    print("  honest d2=%.3f decide=%s | spoof d2=%.3f decide=%s"
          % (fqs.float_d2([1.2, -0.7], R_DEMO), g_h.decide(), fqs.float_d2([20.0, 0.0], R_DEMO), g_s.decide()))
 
    # ---- S7：攻擊與邊界案例（直接竄改電路輸入，繞過 Python 量化器的檢查）----
    def v(**kw):
        d = dict(honest)
        d.update({k: str(x) for k, x in kw.items()})
        return d
 
    c = fqs.policy_constants(POL)
    cases = [
        ("honest_baseline", True, honest, "誠實終端，應通過"),
        ("spoof_200m", False, v(dx=2_000_000), "偽造 200 m"),
        ("inflate_cov_above_cap", False, v(dx=9_000_000, rxx=c["COV_CAP"] * 50, ryy=c["COV_CAP"] * 50),
         "灌大不確定度（超過政策上限）來掩護 900 m 偽造"),
        ("overconfident_cov_below_floor", False, v(rxx=c["COV_FLOOR"] - 1), "謊報過度精準（低於政策下限）"),
        ("dx_beyond_range_2^31", False, v(dx=2 ** 31), "位移超出範圍"),
        ("field_wraparound_dx", False, v(dx=(P_FIELD - 1) // 2), "利用有限域繞回偽裝"),
        ("non_positive_definite_R", False, v(rxy=2_000_000_000), "非正定協方差（|R_xy| 過大）"),
        ("negative_variance", False, v(rxx=-5), "負的變異數"),
        ("inject_policy_tauQ", False, {**honest, "tauQ": "999999999"}, "試圖自帶寬鬆門檻（政策已內建，多餘輸入會被拒）"),
    ]
    dump("tests/adversarial_location.json",
         [{"id": n, "expected_int_decision": e, "desc": d, "input": i} for n, e, i, d in cases])
 
    # ---- S8：合約測試夾具 ----
    fixtures = []
    for name, cid, e, R in [
        ("node_in_disaster_cell", "TW-02390-12156", [0.8, -1.1], [[2.1, 0.2], [0.2, 2.4]]),
        ("authorizer_at_backup_center", "TW-02415-12068", [0.03, -0.02], [[0.012, 0.001], [0.001, 0.011]]),
    ]:
        g, j = gate_json(e, R=R, salt=987654321 + len(fixtures), cell=fqs.cell_key(cid), epoch=30)
        fixtures.append({"id": name, "expected_int_decision": g.decide(), "input": j})
    dump("tests/contract_fixtures_loc.json", fixtures)
 
 
if __name__ == "__main__":
    main()