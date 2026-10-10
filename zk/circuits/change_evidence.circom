pragma circom 2.1.6;
// 災變證據：SAR 雙極化後向散射變化在不確定度下 d² ≥ τ（物理狀態顯著改變）
// 自動產生：python3 zk/gen_circuits.py（Gate-v3，政策來源 fqs.POLICIES["change_evidence"]）— 請勿手改
//   MODE=1  TAU_Q=905478 (τ ≈ 13.81650)  COV_FLOOR=1000000  COV_CAP=400000000
include "mahalanobis_gate.circom";
component main {public [cellKey, epoch]} = MahalanobisGate(1, 905478, 1000000, 400000000);
