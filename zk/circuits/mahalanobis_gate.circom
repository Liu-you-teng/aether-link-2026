pragma circom 2.1.6;

// AETHER-LINK 穹頂鏈：免除法 Mahalanobis 判定電路（FQS v2 / Gate v3）
//
//   d² = (R_yy·dx² − 2R_xy·dx·dy + R_xx·dy²) / det R
//   WITHIN (MODE=0)：τ_q·det − 2^16·quad ≥ 0   位置一致性（GNSS 自報 vs 外部雷達觀測）
//   EXCEED (MODE=1)：2^16·quad − τ_q·det ≥ 0   物理狀態顯著改變（災變證據）
//
// Gate v3 三項約束優化（見 docs/ADR-002）
//   A. 政策區間 COV_FLOOR ≤ R_ii ≤ COV_CAP 已隱含 R_ii 的位元範圍，移除兩道重複的範圍檢查。
//   B. 私密資料位元打包成單一域元素（線性運算，零約束），承諾雜湊由 Poseidon(8) 降為 Poseidon(3)。
//      salt 獨立成一個雜湊輸入，避免以調整 salt 偽造跨網格的相同承諾值。
//   C. τ、COV_FLOOR、COV_CAP 為編譯期常數：τ·det 變為線性，公開訊號 6 → 3，
//      A 的正確性不再依賴合約端檢查。
//
// 位元預算（1 單位 = 1e-4）：|dx|,|dy| < 2^31；1 ≤ R_ii ≤ COV_CAP < 2^48；|R_xy| < 2^48
//   quad < 2^112 → 2^16·quad < 2^128；τ_q·det < 2^120 → 判定量 < 2^130
// 打包：(dx+2^31) | (dy+2^31)<<32 | R_xx<<64 | R_yy<<112 | (R_xy+2^48)<<160，共 209 位元 < 254，唯一可逆。

include "../../vendor/circomlib/bitify.circom";
include "../../vendor/circomlib/poseidon.circom";

template MahalanobisGate(MODE, TAU_Q, COV_FLOOR, COV_CAP) {
    // ---- 編譯期政策檢查 ----
    assert(MODE == 0 || MODE == 1);
    assert(TAU_Q > 0 && TAU_Q < (1 << 24));
    assert(COV_FLOOR >= 1 && COV_FLOOR <= COV_CAP && COV_CAP < (1 << 48));

    // ---- 私密輸入（不上鏈）----
    signal input dx;      // 1e-4 m（或 1e-4 dB），有號
    signal input dy;      // 1e-4 m（或 1e-4 dB），有號
    signal input rxx;     // 單位²
    signal input rxy;     // 單位²，有號
    signal input ryy;     // 單位²
    signal input salt;    // 承諾隨機數

    // ---- 公開輸入 ----
    signal input cellKey; // 網格鍵
    signal input epoch;   // 結算時段

    // ---- 公開輸出 ----
    signal output commitment;

    // 1) 範圍檢查（同時排除域繞回）
    component rDx = Num2Bits(32);  rDx.in <== dx + (1 << 31);
    component rDy = Num2Bits(32);  rDy.in <== dy + (1 << 31);
    component rXy = Num2Bits(49);  rXy.in <== rxy + (1 << 48);

    // 1b) 政策區間 COV_FLOOR ≤ R_ii ≤ COV_CAP（同時保證 1 ≤ R_ii < 2^48）
    component fXx = Num2Bits(48); fXx.in <== rxx - COV_FLOOR;
    component fYy = Num2Bits(48); fYy.in <== ryy - COV_FLOOR;
    component cXx = Num2Bits(48); cXx.in <== COV_CAP - rxx;
    component cYy = Num2Bits(48); cYy.in <== COV_CAP - ryy;

    // 2) 正定性：det ≥ 1
    signal xxyy <== rxx * ryy;
    signal xyxy <== rxy * rxy;
    signal det <== xxyy - xyxy;
    component rDet = Num2Bits(97); rDet.in <== det - 1;

    // 3) 二次型 quad = R_yy dx² − 2 R_xy dx dy + R_xx dy²
    signal dx2 <== dx * dx;
    signal dy2 <== dy * dy;
    signal dxy <== dx * dy;
    signal t1 <== ryy * dx2;
    signal t2 <== rxy * dxy;
    signal t3 <== rxx * dy2;
    signal quad <== t1 - 2 * t2 + t3;

    // 4) 判定式（τ 為常數，τ·det 為線性運算）
    signal diff;
    if (MODE == 0) {
        diff <== TAU_Q * det - 65536 * quad;
    } else {
        diff <== 65536 * quad - TAU_Q * det;
    }
    component rDiff = Num2Bits(130); rDiff.in <== diff;

    // 5) 承諾：打包私密資料 → Poseidon(3)，並綁定網格與時段（防重放、可稽核）
    signal packed <== (dx + (1 << 31))
                    + (dy + (1 << 31)) * (1 << 32)
                    + rxx * (1 << 64)
                    + ryy * (1 << 112)
                    + (rxy + (1 << 48)) * (1 << 160);
    component h = Poseidon(3);
    h.inputs[0] <== packed;
    h.inputs[1] <== salt;
    h.inputs[2] <== cellKey * (1 << 64) + epoch;   // cellKey < 2^40、epoch < 2^64 皆為公開值，拼接唯一
    commitment <== h.out;
}
