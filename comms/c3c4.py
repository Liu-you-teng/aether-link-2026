# -*- coding: utf-8 -*-
"""
c3c4.py — C3 智慧切換與 C4 資源調度的核心演算法（純函式，無 I/O；單元測試見 test_s12.py）

C3 切換
  鏈路依偏好排序：0 本網 home → 1 他網漫遊 roam → 2 低軌終端 term（OneWeb Ku 行動車／預置終端）→ 3 手機直連 d2d；4 = 無
  三種策略只差在「決定第 k 步要用哪條鏈路時看得到什麼」：
    greedy      看第 k−1 步的量測，選最好的可用鏈路（每步重選）
    hysteresis  同上，但要「升級」到更好的鏈路，該鏈路須連續 h_up 步量測可用（遲滯）
    predictive  看第 k 步的預測：衛星幾何由 TLE 精確預測（C1），雨衰由雨量預報（C2），地面網路沿用 k−1 量測
    reactive_now 當下量測（2026-10-23 依審查意見新增的較強基準）：每步開始時量到所有鏈路的「現況」並選最好的，
                但正在使用的鏈路若在本步斷掉，事前無法得知 → 仍是一次無預警中斷（損失 t_fail_s）
  計時：所選鏈路在第 k 步實際不可用 → 強制中斷，損失 t_fail_s 秒後改接當下可用的最佳鏈路；
        預先（計畫內）切換為先接後斷（make-before-break），不損失時間。
  乒乓切換：從 A 切到 B 後，在 pp_win 步內又切回 A。

C4 調度
  waterfill   一個 D2D 波束的時間由多個請求分享：x_i = min(d_i, θ·w_i·d_i)，Σ x_i / ρ_i ≤ 1
              （加權比例公平：同權重者服務比例相同；權重 0 者不服務 = 准入控制）
  place_trucks 依網格分數決定行動車位置；換位置期間離線 move_steps 步
"""
import numpy as np

HOME, ROAM, TERM, D2D, NONE = 0, 1, 2, 3, 4
LINK_NAMES = ("home", "roam", "term", "d2d", "none")


def first_true(mask):
    """mask [G, L] → 每列第一個 True 的索引；全 False 回傳 NONE。"""
    any_ = mask.any(axis=1)
    return np.where(any_, np.argmax(mask, axis=1), NONE)


def run_switching(avail_true, avail_info, strategy, h_up=2, t_fail_s=60.0, step_s=600.0, pp_win=3):
    """
    avail_true [T, G, 4]：第 k 步各鏈路實際是否可用
    avail_info [T, G, 4]：決策第 k 步時看得到的可用性（呼叫端依策略準備：反應式 = 第 k−1 步量測；預測式 = 預測）
    回傳 link [T,G]（實際使用；NONE=無）、lost_s [T,G]、forced/switch/pingpong [T,G] bool
    """
    T, G, L = avail_true.shape
    assert L == 4 and avail_info.shape == avail_true.shape
    assert strategy in ("greedy", "hysteresis", "predictive", "reactive_now")
    link = np.full((T, G), NONE, dtype=np.int8)
    lost = np.zeros((T, G))
    forced = np.zeros((T, G), dtype=bool)
    switch = np.zeros((T, G), dtype=bool)
    pingpong = np.zeros((T, G), dtype=bool)
    run = np.zeros((G, 4), dtype=np.int32)            # 各鏈路「連續可用」的決策步數（遲滯用）
    prev = np.full(G, NONE, dtype=np.int8)             # 上一步實際鏈路
    last_link = np.full(G, NONE, dtype=np.int8)        # 最近一次非 NONE 的鏈路
    sw_step = np.full(G, -10 ** 6)                     # 最近一次切換的時刻與來源鏈路（乒乓判定）
    sw_from = np.full(G, NONE, dtype=np.int8)
    g = np.arange(G)
    rank = np.arange(4)[None, :]
    for k in range(T):
        info, true = avail_info[k], avail_true[k]
        run = np.where(info, run + 1, 0)
        best_info = first_true(info)
        if strategy == "hysteresis":
            prev_ok = (prev != NONE) & info[g, np.minimum(prev, 3)]
            better = info & (run >= h_up) & (rank < prev[:, None])   # 比目前好、且已穩定 h_up 步
            up_cand = first_true(better)
            plan = np.where(prev_ok, np.where(up_cand != NONE, up_cand, prev), best_info)
        else:
            plan = best_info
        plan = plan.astype(np.int8)
        best_true = first_true(true).astype(np.int8)
        if strategy == "reactive_now":
            # 當下量測：選的一定是現在可用的；但上一步在用的鏈路本步斷了 → 無預警中斷（斷了才知道）
            plan = best_true
            f = (prev != NONE) & ~true[g, np.minimum(prev, 3)]
            late = np.zeros(G, dtype=bool)
            eff = best_true
            lost[k] = np.where(eff == NONE, step_s, np.where(f, t_fail_s, 0.0))
            forced[k] = f
            s = (eff != NONE) & (last_link != NONE) & (eff != last_link)
            switch[k] = s
            pingpong[k] = s & (eff == sw_from) & (k - sw_step <= pp_win)
            sw_from = np.where(s, last_link, sw_from)
            sw_step = np.where(s, k, sw_step)
            last_link = np.where(eff != NONE, eff, last_link)
            prev = eff
            link[k] = eff
            continue
        has_plan = plan != NONE
        f = has_plan & ~true[g, np.minimum(plan, 3)]
        late = ~has_plan & (best_true != NONE)          # 決策時以為沒得用、實際上有：偵測到後才接上
        eff = np.where(f | late, best_true, plan).astype(np.int8)
        lost[k] = np.where(eff == NONE, step_s, np.where(f | late, t_fail_s, 0.0))
        forced[k] = f
        s = (eff != NONE) & (last_link != NONE) & (eff != last_link)
        switch[k] = s
        pingpong[k] = s & (eff == sw_from) & (k - sw_step <= pp_win)
        sw_from = np.where(s, last_link, sw_from)
        sw_step = np.where(s, k, sw_step)
        last_link = np.where(eff != NONE, eff, last_link)
        prev = eff
        link[k] = eff
    return {"link": link, "lost_s": lost, "forced": forced, "switch": switch, "pingpong": pingpong}


def waterfill(demand, rate, weight, capacity=1.0, iters=60):
    """
    一個波束的時間分配：x_i = min(d_i, θ·w_i·d_i)，限制 Σ x_i/ρ_i ≤ capacity。
    demand d_i（Mbps）、rate ρ_i（該請求所在網格用滿整個波束時的速率，Mbps）、weight w_i ≥ 0。
    回傳 x（Mbps）。ρ_i ≤ 0 的請求無法服務（x=0）。
    """
    d = np.asarray(demand, float); r = np.asarray(rate, float); w = np.asarray(weight, float)
    ok = (r > 0) & (w > 0) & (d > 0)
    x = np.zeros_like(d)
    if not ok.any():
        return x
    d, r, w = d[ok], r[ok], w[ok]
    if (d / r).sum() <= capacity:
        x[ok] = d
        return x
    lo, hi = 0.0, 1.0 / w.min()                         # θ = hi 時所有人都被滿足
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if (np.minimum(d, mid * w * d) / r).sum() > capacity:
            hi = mid
        else:
            lo = mid
    x[ok] = np.minimum(d, lo * w * d)
    return x


def waterfill_tiered(tiers, capacity=1.0):
    """
    分層調度（公共需求優先，2026-10-23 依審查意見新增）：
    tiers = [(demand, rate, weight), ...]，依序為「公共安全／受災民眾」「付費服務等級（SLA）」…
    先以全部容量服務第 0 層；第 0 層全數滿足後剩下的波束時間才給第 1 層，依此類推。
    回傳 [x_0, x_1, ...]（Mbps）與各層用掉的波束時間比例。
    """
    xs, used, left = [], [], float(capacity)
    for d, r, w in tiers:
        d = np.asarray(d, float); r = np.asarray(r, float)
        x = waterfill(d, r, w, capacity=max(left, 0.0)) if left > 1e-12 else np.zeros_like(d)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = float(np.where(r > 0, x / r, 0.0).sum())
        xs.append(x); used.append(t); left -= t
    return xs, used


def place_trucks(score, current, n, mode, onset=None):
    """
    score [C]：本決策時刻各網格分數（≤ 0 表示無需求）；current [n]：目前位置（-1 = 尚未部署）
    mode = "top"   ：取分數最高的 n 格（已在其中的車不動）
    mode = "keep"  ：先到先得 — 已部署且該格仍有需求者不動；空車依 onset（需求開始時刻）先後補位
    回傳 (new_positions [n], moved [n] bool)
    """
    current = np.asarray(current, int)
    cand = np.where(score > 0)[0]
    if mode == "top":
        target = cand[np.argsort(-score[cand], kind="stable")][:n]
        stay = np.array([c in set(target) for c in current]) & (current >= 0)
    elif mode == "keep":
        stay = (current >= 0) & np.array([c >= 0 and score[c] > 0 for c in current])
        order = cand[np.lexsort((-score[cand], onset[cand]))] if len(cand) else cand
        target = order
    else:
        raise ValueError(mode)
    new = current.copy()
    occupied = set(current[stay].tolist())
    free_targets = [c for c in target if c not in occupied]
    for i in np.where(~stay)[0]:
        if free_targets:                    # 沒有新目標的車原地待命（不移動、不付移動成本）
            new[i] = free_targets.pop(0)
    moved = (new != current) & (new >= 0)
    return new, moved


def jain(x):
    x = np.asarray(x, float)
    return float(x.sum() ** 2 / (len(x) * (x ** 2).sum())) if len(x) and (x ** 2).sum() > 0 else float("nan")
