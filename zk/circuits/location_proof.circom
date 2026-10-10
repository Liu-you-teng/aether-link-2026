pragma circom 2.1.6;
// 外部觀測位置證明：GNSS 自報位置與獨立雷達觀測的差向量，在合併協方差下 d² ≤ τ
// 自動產生：python3 zk/gen_circuits.py（Gate-v3，政策來源 fqs.POLICIES["location_proof"]）— 請勿手改
//   MODE=0  TAU_Q=905349 (τ ≈ 13.81453)  COV_FLOOR=10000  COV_CAP=10000000000
include "mahalanobis_gate.circom";
component main {public [cellKey, epoch]} = MahalanobisGate(0, 905349, 10000, 10000000000);
