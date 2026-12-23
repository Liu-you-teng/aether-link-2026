// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IGroth16Verifier3, Proof, PubIdx} from "./IVerifiers.sol";

/// @title DECRegistry — 災變事件證書（Disaster Event Certificate）登錄與狀態機
/// @notice 衛星是中立裁判：結算依據只能來自「獨立觀測者」的簽章證據，任何電信業者都不能自行宣告。
///
///   狀態：NONE → SUSPECTED（黃燈，快速層：開通漫遊、結算待決）
///                 → CONFIRMED（紅燈，可結算）| REJECTED（駁回，並記錄謊報方）
///
///   證據路徑
///     - confirmByDamage：SAR 雙極化變化的零知識證明（d² ≥ τ）+ k-of-n 觀測者對承諾值的簽章
///     - confirmByHazard：危害窗證據（GNSS-R 高風速、夜光停電）之 k-of-n 簽章摘要
///     - reject：仲裁者已觀測該網格、無損毀且已復電，而仍有停機回報 → 記錄謊報方代碼
///
///   電路政策（τ、協方差上下限）已編譯進驗證金鑰；驗證器位址不可變更，因此規則無法事後放寬。
contract DECRegistry {
    enum State { NONE, SUSPECTED, CONFIRMED, REJECTED }
    enum Tier { FAST, ARBITER }

    struct Cert {
        State state;
        uint64 updatedAt;
        bytes32 evidence;     // 證據摘要（證明承諾值或簽章資料雜湊）
        bytes8 culprit;       // 駁回時的謊報方代碼（如 "C"）
    }

    uint256 public constant VERIFY_GAS = 400_000;              // 正常驗證約 21 萬 gas（S8／S14 實測）

    address public governance;
    IGroth16Verifier3 public immutable changeVerifier;

    mapping(Tier => mapping(address => bool)) public isOracle;
    mapping(Tier => uint8) public threshold;
    mapping(bytes32 => Cert) internal _certs;                 // key = keccak(cellKey, epoch)
    mapping(uint256 => bool) public commitmentUsed;           // 防重放

    event OracleSet(Tier tier, address oracle, bool enabled);
    event DECUpdated(uint256 indexed cellKey, uint256 indexed epoch, State state, bytes32 evidence, bytes8 culprit);

    error NotGovernance();
    error BadProof();
    error Replay();
    error NotEnoughSignatures();
    error InvalidTransition();

    modifier onlyGov() {
        if (msg.sender != governance) revert NotGovernance();
        _;
    }

    constructor(IGroth16Verifier3 _changeVerifier, uint8 fastK, uint8 arbiterK) {
        governance = msg.sender;
        changeVerifier = _changeVerifier;
        threshold[Tier.FAST] = fastK;
        threshold[Tier.ARBITER] = arbiterK;
    }

    // ------------------------------------------------------------------ 治理
    function setOracle(Tier tier, address oracle, bool enabled) external onlyGov {
        isOracle[tier][oracle] = enabled;
        emit OracleSet(tier, oracle, enabled);
    }

    // ------------------------------------------------------------------ 查詢
    function key(uint256 cellKey, uint256 epoch) public pure returns (bytes32) {
        return keccak256(abi.encode(cellKey, epoch));
    }

    function stateOf(uint256 cellKey, uint256 epoch) external view returns (State) {
        return _certs[key(cellKey, epoch)].state;
    }

    function certOf(uint256 cellKey, uint256 epoch) external view returns (Cert memory) {
        return _certs[key(cellKey, epoch)];
    }

    /// 觀測者簽章的訊息（EIP-191 personal_sign 格式）
    function attestationDigest(bytes32 action, uint256 cellKey, uint256 epoch, bytes32 evidence, bytes8 culprit)
        public
        view
        returns (bytes32)
    {
        bytes32 inner = keccak256(abi.encode(block.chainid, address(this), action, cellKey, epoch, evidence, culprit));
        return keccak256(abi.encodePacked("\x19Ethereum Signed Message:\n32", inner));
    }

    // ------------------------------------------------------------------ 快速層（黃燈）
    function markSuspected(uint256 cellKey, uint256 epoch, bytes32 evidence, bytes[] calldata sigs) external {
        _requireSigs(Tier.FAST, attestationDigest("SUSPECTED", cellKey, epoch, evidence, bytes8(0)), sigs);
        Cert storage c = _certs[key(cellKey, epoch)];
        if (c.state != State.NONE) revert InvalidTransition();
        _set(c, cellKey, epoch, State.SUSPECTED, evidence, bytes8(0));
    }

    // ------------------------------------------------------------------ 仲裁層（紅燈 / 駁回）
    /// @param p     ChangeEvidence 電路證明（SAR 變化 d² ≥ τ）
    /// @param sigs  仲裁觀測者對 (commitment) 的簽章：證明被承諾的觀測值確實來自衛星資料
    function confirmByDamage(uint256 epoch, Proof calldata p, bytes[] calldata sigs) external {
        uint256 cm = p.pub[PubIdx.COMMITMENT];
        if (commitmentUsed[cm]) revert Replay();
        // 驗證器燃料上限：無效曲線點會讓配對預編譯吃光全部轉入的燃料；
        // 閘道代轉現場封包時若不設上限，一個竄改封包就能耗盡閘道的燃料（S14 實測 1.02e9 gas）。
        try changeVerifier.verifyProof{gas: VERIFY_GAS}(p.a, p.b, p.c, p.pub) returns (bool ok) {
            if (!ok) revert BadProof();
        } catch {
            revert BadProof();
        }
        uint256 cellKey = p.pub[PubIdx.CELL_KEY];
        // 衛星觀測時段（p.pub[EPOCH]）不得晚於被認證的結算時段
        if (p.pub[PubIdx.EPOCH] > epoch) revert InvalidTransition();
        _requireSigs(Tier.ARBITER, attestationDigest("DAMAGE", cellKey, p.pub[PubIdx.EPOCH], bytes32(cm), bytes8(0)), sigs);
        commitmentUsed[cm] = true;
        Cert storage c = _certs[key(cellKey, epoch)];
        if (c.state == State.CONFIRMED) revert InvalidTransition();
        _set(c, cellKey, epoch, State.CONFIRMED, bytes32(cm), bytes8(0));
    }

    function confirmByHazard(uint256 cellKey, uint256 epoch, bytes32 evidence, bytes[] calldata sigs) external {
        _requireSigs(Tier.ARBITER, attestationDigest("HAZARD", cellKey, epoch, evidence, bytes8(0)), sigs);
        Cert storage c = _certs[key(cellKey, epoch)];
        if (c.state == State.CONFIRMED) revert InvalidTransition();
        _set(c, cellKey, epoch, State.CONFIRMED, evidence, bytes8(0));
    }

    function reject(uint256 cellKey, uint256 epoch, bytes32 evidence, bytes8 culprit, bytes[] calldata sigs) external {
        _requireSigs(Tier.ARBITER, attestationDigest("REJECT", cellKey, epoch, evidence, culprit), sigs);
        Cert storage c = _certs[key(cellKey, epoch)];
        if (c.state == State.CONFIRMED) revert InvalidTransition(); // 已確認的災情不可被推翻
        _set(c, cellKey, epoch, State.REJECTED, evidence, culprit);
    }

    // ------------------------------------------------------------------ 內部
    function _set(Cert storage c, uint256 cellKey, uint256 epoch, State s, bytes32 ev, bytes8 culprit) internal {
        c.state = s;
        c.updatedAt = uint64(block.timestamp);
        c.evidence = ev;
        c.culprit = culprit;
        emit DECUpdated(cellKey, epoch, s, ev, culprit);
    }

    function _requireSigs(Tier tier, bytes32 digest, bytes[] calldata sigs) internal view {
        uint8 need = threshold[tier];
        uint256 ok;
        address last;
        for (uint256 i; i < sigs.length; ++i) {
            address s = _recover(digest, sigs[i]);
            // 要求簽章者位址嚴格遞增：防止同一觀測者重複計票
            if (s <= last) continue;
            last = s;
            if (isOracle[tier][s]) ++ok;
        }
        if (ok < need) revert NotEnoughSignatures();
    }

    function _recover(bytes32 digest, bytes calldata sig) internal pure returns (address) {
        if (sig.length != 65) return address(0);
        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := calldataload(sig.offset)
            s := calldataload(add(sig.offset, 32))
            v := byte(0, calldataload(add(sig.offset, 64)))
        }
        if (uint256(s) > 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0) return address(0);
        return ecrecover(digest, v, r, s);
    }
}