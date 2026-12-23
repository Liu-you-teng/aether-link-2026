// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// Groth16 驗證器介面（由 snarkjs 自動產生的 LocationProofVerifier / ChangeEvidenceVerifier）
/// Gate v3：政策（τ、協方差上下限）已編譯進電路與驗證金鑰，公開訊號只剩 [commitment, cellKey, epoch]
interface IGroth16Verifier3 {
    function verifyProof(
        uint256[2] calldata pA,
        uint256[2][2] calldata pB,
        uint256[2] calldata pC,
        uint256[3] calldata pub
    ) external view returns (bool);
}

struct Proof {
    uint256[2] a;
    uint256[2][2] b;
    uint256[2] c;
    uint256[3] pub;
}

library PubIdx {
    uint256 internal constant COMMITMENT = 0;
    uint256 internal constant CELL_KEY = 1;
    uint256 internal constant EPOCH = 2;
}
