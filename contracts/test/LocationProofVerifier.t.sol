// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
import "forge-std/Test.sol";
import "../src/verifiers/LocationProofVerifier.sol";
import "./fixtures/LocFixture.sol";

/// S8：真實 Groth16 位置證明於 EVM 上驗證（Gate v3：公開訊號 [commitment, cellKey, epoch]）
contract LocationProofVerifierTest is Test {
    LocationProofVerifier v;

    function setUp() public {
        v = new LocationProofVerifier();
    }

    function test_RealProofVerifiesOnEVM() public view {
        (uint256[2] memory a, uint256[2][2] memory b, uint256[2] memory c, uint256[3] memory p) = LocFixture.proof();
        assertTrue(v.verifyProof(a, b, c, p));
    }

    function test_TamperedCellRejected() public view {
        (uint256[2] memory a, uint256[2][2] memory b, uint256[2] memory c, uint256[3] memory p) = LocFixture.proof();
        p[1] += 1; // 把證明挪用到相鄰網格
        assertFalse(v.verifyProof(a, b, c, p));
    }

    function test_TamperedEpochRejected() public view {
        (uint256[2] memory a, uint256[2][2] memory b, uint256[2] memory c, uint256[3] memory p) = LocFixture.proof();
        p[2] += 1; // 把證明挪用到其他結算時段
        assertFalse(v.verifyProof(a, b, c, p));
    }

    function test_TamperedCommitmentRejected() public view {
        (uint256[2] memory a, uint256[2][2] memory b, uint256[2] memory c, uint256[3] memory p) = LocFixture.proof();
        p[0] ^= 1; // 竄改承諾值（換成別筆觀測）
        assertFalse(v.verifyProof(a, b, c, p));
    }

    function test_GasCost() public {
        (uint256[2] memory a, uint256[2][2] memory b, uint256[2] memory c, uint256[3] memory p) = LocFixture.proof();
        uint256 g = gasleft();
        v.verifyProof(a, b, c, p);
        emit log_named_uint("verify gas", g - gasleft());
    }
}
