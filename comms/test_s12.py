#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_s12.py — C3／C4 演算法的性質檢驗（手算可驗證的小例子）

  T1 waterfill 容量守恆：超額時 Σ x/ρ = 1；不超額時全數滿足
  T2 waterfill 同權重 → 服務比例相同；權重 0 → 不服務；權重 3 者服務比例 ≥ 權重 1 者
  T3 閃斷鏈路（每 2 步斷 1 步）：遲滯的切換次數 < 貪婪；完美預測的強制中斷 = 0
  T4 乒乓判定：A→B→A 在視窗內記 1 次；視窗外記 0 次
  T5 行動車：top 模式取最高分；keep 模式先到先得、已部署且仍有需求者不動
  T6 Jain 公平指數：全相等 = 1；一人獨占 = 1/n

執行：python3 comms/test_s12.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c3c4 as cc  # noqa: E402


def check(name, ok, detail):
    print("%s %-52s %s" % ("[ok]  " if ok else "[FAIL]", name, detail))
    return ok


def flap_trace(T=12):
    """單一用戶：本網、漫遊皆無；終端第 2、5、8、11 步斷；D2D 一直可用。"""
    a = np.zeros((T, 1, 4), dtype=bool)
    a[:, 0, cc.TERM] = [(k % 3) != 2 for k in range(T)]
    a[:, 0, cc.D2D] = True
    return a


def reactive(a):
    info = np.empty_like(a)
    info[0] = a[0]
    info[1:] = a[:-1]
    return info


def test_reactive_now_counts_unannounced_drop():
    import c3c4 as cc
    T, G = 4, 1
    a = np.zeros((T, G, 4), dtype=bool)
    a[:, 0, cc.D2D] = True
    a[:2, 0, cc.TERM] = True                      # 終端在第 2 步起斷掉
    r = cc.run_switching(a, a, "reactive_now", t_fail_s=60)
    assert r["link"][:, 0].tolist() == [cc.TERM, cc.TERM, cc.D2D, cc.D2D]
    assert r["forced"][:, 0].tolist() == [False, False, True, False]   # 斷了才知道：一次無預警中斷
    p = cc.run_switching(a, a, "predictive", t_fail_s=60)                # 預測完全正確時：先接後斷，不中斷
    assert not p["forced"].any()


def test_tiered_public_first():
    import c3c4 as cc
    # 兩個請求同在一個波束，速率 10 Mbps：容量 = 10 Mbps
    pub = (np.array([4.0]), np.array([10.0]), np.array([1.0]))
    sla = (np.array([8.0]), np.array([10.0]), np.array([1.0]))
    # (1) 公共需求低於容量：公共全滿足，SLA 拿剩下的 6
    (xp, xs), used = cc.waterfill_tiered([pub, sla])
    assert abs(xp[0] - 4.0) < 1e-6 and abs(xs[0] - 6.0) < 1e-6
    # (2) 公共需求剛好等於容量：SLA 拿 0
    pub2 = (np.array([10.0]), np.array([10.0]), np.array([1.0]))
    (xp, xs), _ = cc.waterfill_tiered([pub2, sla])
    assert abs(xp[0] - 10.0) < 1e-6 and xs[0] < 1e-9
    # (3) 公共需求超過容量：公共分完全部容量，SLA 仍是 0（付費不能插隊）
    pub3 = (np.array([12.0, 6.0]), np.array([10.0, 10.0]), np.array([3.0, 1.0]))
    (xp, xs), used = cc.waterfill_tiered([pub3, sla])
    assert abs(xp.sum() - 10.0) < 1e-3 and xs[0] < 1e-9 and abs(used[0] - 1.0) < 1e-3


def main():
    res = []
    d, r = np.array([2.0, 2.0, 4.0]), np.array([4.0, 4.0, 4.0])
    x = cc.waterfill(d, r, np.ones(3))
    x2 = cc.waterfill([1.0, 1.0], [4.0, 4.0], [1.0, 1.0])
    res.append(check("T1 waterfill 容量守恆", abs((x / r).sum() - 1) < 1e-9 and np.allclose(x2, [1, 1]),
                     "超額：Σx/ρ = %.6f；不超額：%s" % ((x / r).sum(), x2.tolist())))
    w = cc.waterfill([2.0, 2.0, 2.0, 2.0], [4.0] * 4, [1.0, 1.0, 3.0, 0.0])
    frac = w / 2.0
    res.append(check("T2 waterfill 權重性質", abs(frac[0] - frac[1]) < 1e-9 and frac[3] == 0 and frac[2] >= frac[0],
                     "服務比例 %s" % np.round(frac, 3).tolist()))
    a = flap_trace()
    g = cc.run_switching(a, reactive(a), "greedy")
    h = cc.run_switching(a, reactive(a), "hysteresis", h_up=2)
    p = cc.run_switching(a, a, "predictive")
    res.append(check("T3 閃斷鏈路：遲滯 < 貪婪；完美預測零強制中斷",
                     h["switch"].sum() < g["switch"].sum() and p["forced"].sum() == 0 and g["forced"].sum() > 0,
                     "切換 貪婪 %d／遲滯 %d；強制中斷 貪婪 %d／預測 %d" % (
                         g["switch"].sum(), h["switch"].sum(), g["forced"].sum(), p["forced"].sum())))
    t = np.zeros((6, 1, 4), dtype=bool)
    t[:, 0, cc.TERM] = [1, 0, 1, 1, 1, 1]
    t[:, 0, cc.D2D] = True
    pp = cc.run_switching(t, t, "predictive", pp_win=3)
    pp1 = cc.run_switching(t, t, "predictive", pp_win=0)
    res.append(check("T4 乒乓判定（A→B→A）", pp["pingpong"].sum() == 1 and pp1["pingpong"].sum() == 0,
                     "視窗 3 步：%d 次；視窗 0 步：%d 次" % (pp["pingpong"].sum(), pp1["pingpong"].sum())))
    score = np.array([0.0, 5.0, 1.0, 9.0, 3.0])
    top, mv = cc.place_trucks(score, [-1, 4], 2, "top")
    keep, mv2 = cc.place_trucks(score, [4, -1], 2, "keep", onset=np.array([0, 3, 1, 9, 2]))
    res.append(check("T5 行動車配置", sorted(top.tolist()) == [1, 3] and keep.tolist() == [4, 2] and not mv2[0],
                     "top → %s（移動 %s）；keep → %s（移動 %s）" % (top.tolist(), mv.tolist(), keep.tolist(), mv2.tolist())))
    res.append(check("T6 Jain 公平指數", abs(cc.jain([1, 1, 1, 1]) - 1) < 1e-12 and abs(cc.jain([1, 0, 0, 0]) - 0.25) < 1e-12,
                     "%.3f / %.3f" % (cc.jain([1, 1, 1, 1]), cc.jain([1, 0, 0, 0]))))
    for name, fn in (("T7 當下量測的反應式仍有無預警中斷，預測式可先接後斷", test_reactive_now_counts_unannounced_drop),
                     ("T8 分層調度：公共需求低於／等於／超過容量，SLA 只拿剩餘", test_tiered_public_first)):
        try:
            fn(); ok = True; msg = "ok"
        except AssertionError as e:
            ok = False; msg = "失敗 %s" % e
        res.append(check(name, ok, msg))
    print("\n%d/%d 通過" % (sum(res), len(res)))
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
