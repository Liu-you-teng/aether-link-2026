// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import {DECRegistry} from "../src/DECRegistry.sol";
import {IGroth16Verifier3, Proof} from "../src/IVerifiers.sol";
import {ChangeEvidenceVerifier} from "../src/verifiers/ChangeEvidenceVerifier.sol";
import {PacketChgFixture} from "./fixtures/PacketChgFixture.sol";

/// S14：災變證書狀態機 × 真實 SAR 變化證明（經 244 B 封包往返後解回）
///   NONE →(快速層 k-of-n)→ SUSPECTED →(仲裁層：零知識證明 + k-of-n)→ CONFIRMED
///                                   →(仲裁層 k-of-n，記錄謊報方)→ REJECTED
contract DECRegistryTest is Test {
    DECRegistry reg;
    ChangeEvidenceVerifier ver;
    uint256[3] fastPk = [uint256(0xA11), 0xA12, 0xA13];
    uint256[3] arbPk = [uint256(0xB21), 0xB22, 0xB23];
    uint256 constant OUTSIDER = 0xC0FFEE;

    function setUp() public {
        ver = new ChangeEvidenceVerifier();
        reg = new DECRegistry(IGroth16Verifier3(address(ver)), 2, 2);      // 兩層皆 2-of-3
        for (uint256 i; i < 3; ++i) {
            reg.setOracle(DECRegistry.Tier.FAST, vm.addr(fastPk[i]), true);
            reg.setOracle(DECRegistry.Tier.ARBITER, vm.addr(arbPk[i]), true);
        }
    }

    // ---------------------------------------------------------------- 工具
    function _proof() internal pure returns (Proof memory p) {
        (p.a, p.b, p.c, p.pub) = PacketChgFixture.proof();
    }

    /// 依位址遞增排序後簽章（合約要求簽章者位址嚴格遞增，防同一觀測者重複計票）
    function _sign(uint256[] memory pks, bytes32 digest) internal pure returns (bytes[] memory sigs) {
        for (uint256 i; i < pks.length; ++i) {
            for (uint256 j = i + 1; j < pks.length; ++j) {
                if (vm.addr(pks[j]) < vm.addr(pks[i])) (pks[i], pks[j]) = (pks[j], pks[i]);
            }
        }
        sigs = new bytes[](pks.length);
        for (uint256 i; i < pks.length; ++i) {
            (uint8 v, bytes32 r, bytes32 s) = vm.sign(pks[i], digest);
            sigs[i] = abi.encodePacked(r, s, v);
        }
    }

    function _two(uint256[3] storage pk) internal view returns (uint256[] memory a) {
        a = new uint256[](2);
        a[0] = pk[0];
        a[1] = pk[1];
    }

    function _suspect(uint256 cellKey, uint256 epoch) internal {
        bytes32 ev = keccak256("telecom outage report + GNSS-R hazard window");
        reg.markSuspected(cellKey, epoch, ev, _sign(_two(fastPk), reg.attestationDigest("SUSPECTED", cellKey, epoch, ev, bytes8(0))));
    }

    function _damageSigs(Proof memory p) internal view returns (bytes[] memory) {
        return _sign(_two(arbPk), reg.attestationDigest("DAMAGE", p.pub[1], p.pub[2], bytes32(p.pub[0]), bytes8(0)));
    }

    // ---------------------------------------------------------------- 主流程
    function test_PacketProofVerifiesOnEVM() public view {
        Proof memory p = _proof();
        assertTrue(ver.verifyProof(p.a, p.b, p.c, p.pub));
        assertEq(PacketChgFixture.PACKET.length, 244);
    }

    function test_FullLifecycle_SuspectedToConfirmed() public {
        Proof memory p = _proof();
        uint256 epoch = p.pub[2];
        _suspect(p.pub[1], epoch);
        assertEq(uint256(reg.stateOf(p.pub[1], epoch)), uint256(DECRegistry.State.SUSPECTED));
        reg.confirmByDamage(epoch, p, _damageSigs(p));
        DECRegistry.Cert memory c = reg.certOf(p.pub[1], epoch);
        assertEq(uint256(c.state), uint256(DECRegistry.State.CONFIRMED));
        assertEq(c.evidence, bytes32(p.pub[0]));                        // 證據 = 證明的承諾值
    }

    function test_RejectRecordsCulprit() public {
        uint256 cellKey = 239012156; uint256 epoch = 486000;
        _suspect(cellKey, epoch);
        bytes32 ev = keccak256("SAR no damage + night lights restored");
        reg.reject(cellKey, epoch, ev, bytes8("C"),
            _sign(_two(arbPk), reg.attestationDigest("REJECT", cellKey, epoch, ev, bytes8("C"))));
        DECRegistry.Cert memory c = reg.certOf(cellKey, epoch);
        assertEq(uint256(c.state), uint256(DECRegistry.State.REJECTED));
        assertEq(c.culprit, bytes8("C"));
    }

    // ---------------------------------------------------------------- 攻擊與錯誤
    function test_ReplaySameProofRejected() public {
        Proof memory p = _proof();
        bytes[] memory sigs = _damageSigs(p);                            // 先簽好：expectRevert 只管「下一個」外部呼叫
        reg.confirmByDamage(p.pub[2], p, sigs);
        vm.expectRevert(DECRegistry.Replay.selector);
        reg.confirmByDamage(p.pub[2] + 1, p, sigs);                      // 同一份證據挪用到下一個結算時段
    }

    function test_TamperedProofRejected() public {
        Proof memory p = _proof();
        bytes[] memory sigs = _damageSigs(p);
        p.c[0] ^= 1;
        uint256 g = gasleft();
        vm.expectRevert(DECRegistry.BadProof.selector);
        reg.confirmByDamage(p.pub[2], p, sigs);
        uint256 used = g - gasleft();
        emit log_named_uint("gas burned by tampered proof (capped)", used);
        assertLt(used, 600_000);                                          // 竄改封包最多燒掉驗證器上限
    }

    function test_ProofMovedToOtherCellRejected() public {
        Proof memory p = _proof();
        p.pub[1] += 1;                                                    // 把 A 格的證據挪去 B 格
        bytes[] memory sigs = _damageSigs(p);
        vm.expectRevert(DECRegistry.BadProof.selector);
        reg.confirmByDamage(p.pub[2], p, sigs);
    }

    function test_ObservationAfterSettlementEpochRejected() public {
        Proof memory p = _proof();
        bytes[] memory sigs = _damageSigs(p);
        vm.expectRevert(DECRegistry.InvalidTransition.selector);
        reg.confirmByDamage(p.pub[2] - 1, p, sigs);                      // 結算時段早於觀測時刻
    }

    function test_OneSignatureNotEnough() public {
        uint256[] memory one = new uint256[](1);
        one[0] = fastPk[0];
        bytes32 ev = keccak256("x");
        bytes[] memory sigs = _sign(one, reg.attestationDigest("SUSPECTED", 1, 1, ev, bytes8(0)));
        vm.expectRevert(DECRegistry.NotEnoughSignatures.selector);
        reg.markSuspected(1, 1, ev, sigs);
    }

    function test_DuplicateSignerNotDoubleCounted() public {
        uint256[] memory one = new uint256[](1);
        one[0] = fastPk[0];
        bytes32 ev = keccak256("x");
        bytes[] memory s1 = _sign(one, reg.attestationDigest("SUSPECTED", 1, 1, ev, bytes8(0)));
        bytes[] memory dup = new bytes[](2);
        dup[0] = s1[0];
        dup[1] = s1[0];
        vm.expectRevert(DECRegistry.NotEnoughSignatures.selector);
        reg.markSuspected(1, 1, ev, dup);
    }

    function test_OutsiderSignatureIgnored() public {
        uint256[] memory pks = new uint256[](2);
        pks[0] = fastPk[0];
        pks[1] = OUTSIDER;                                                // 電信業者自己的金鑰不算觀測者
        bytes32 ev = keccak256("x");
        bytes[] memory sigs = _sign(pks, reg.attestationDigest("SUSPECTED", 1, 1, ev, bytes8(0)));
        vm.expectRevert(DECRegistry.NotEnoughSignatures.selector);
        reg.markSuspected(1, 1, ev, sigs);
    }

    function test_FastTierCannotConfirm() public {
        Proof memory p = _proof();
        bytes[] memory sigs = _sign(_two(fastPk), reg.attestationDigest("DAMAGE", p.pub[1], p.pub[2], bytes32(p.pub[0]), bytes8(0)));
        vm.expectRevert(DECRegistry.NotEnoughSignatures.selector);
        reg.confirmByDamage(p.pub[2], p, sigs);
    }

    function test_ConfirmedCannotBeRejected() public {
        Proof memory p = _proof();
        reg.confirmByDamage(p.pub[2], p, _damageSigs(p));
        bytes32 ev = keccak256("late reject");
        bytes[] memory sigs = _sign(_two(arbPk), reg.attestationDigest("REJECT", p.pub[1], p.pub[2], ev, bytes8("A")));
        vm.expectRevert(DECRegistry.InvalidTransition.selector);
        reg.reject(p.pub[1], p.pub[2], ev, bytes8("A"), sigs);
    }

    function test_SignatureBoundToChainAndContract() public {
        bytes32 ev = keccak256("x");
        bytes32 d1 = reg.attestationDigest("SUSPECTED", 1, 1, ev, bytes8(0));
        DECRegistry other = new DECRegistry(IGroth16Verifier3(address(ver)), 2, 2);
        assertTrue(d1 != other.attestationDigest("SUSPECTED", 1, 1, ev, bytes8(0)));   // 不能拿去別的合約重放
        vm.chainId(999);
        assertTrue(d1 != reg.attestationDigest("SUSPECTED", 1, 1, ev, bytes8(0)));     // 不能拿去別條鏈重放
    }

    // ---------------------------------------------------------------- 成本
    function test_GasPerAction() public {
        Proof memory p = _proof();
        uint256 epoch = p.pub[2];
        bytes32 ev = keccak256("hazard");
        bytes[] memory s1 = _sign(_two(fastPk), reg.attestationDigest("SUSPECTED", p.pub[1], epoch, ev, bytes8(0)));
        bytes[] memory s2 = _damageSigs(p);
        uint256 g = gasleft();
        reg.markSuspected(p.pub[1], epoch, ev, s1);
        emit log_named_uint("gas markSuspected (2-of-3)", g - gasleft());
        g = gasleft();
        reg.confirmByDamage(epoch, p, s2);
        emit log_named_uint("gas confirmByDamage (Groth16 + 2-of-3)", g - gasleft());
        bytes[] memory s3 = _sign(_two(arbPk), reg.attestationDigest("REJECT", 7, 7, ev, bytes8("C")));
        g = gasleft();
        reg.reject(7, 7, ev, bytes8("C"), s3);
        emit log_named_uint("gas reject (2-of-3)", g - gasleft());
        bytes[] memory s4 = _sign(_two(arbPk), reg.attestationDigest("HAZARD", 8, 8, ev, bytes8(0)));
        g = gasleft();
        reg.confirmByHazard(8, 8, ev, s4);
        emit log_named_uint("gas confirmByHazard (2-of-3)", g - gasleft());
    }

    // ---------------------------------------------------------------- 閘道費用控制（2026-10-23 依審查意見新增）
    // 誰付 gas：把交易送上鏈的是地面閘道（msg.sender），燃料由閘道支付，不是攻擊者。
    // 對策：閘道先以 eth_call（唯讀呼叫，不上鏈、不花燃料）在本地驗證證明，只有通過的才送交易。

    /// 正常案例：閘道預驗證擋下 50 個竄改封包，鏈上狀態不變、閘道零燃料支出；之後誠實封包照常確認。
    function test_GatewayPrevalidationFiltersFlood() public {
        Proof memory good = _proof();
        bytes[] memory sigs = _damageSigs(good);
        uint256 rejected;
        for (uint256 i; i < 50; ++i) {
            Proof memory bad = _proof();
            bad.c[0] ^= (i + 1);                                          // 每個攻擊封包竄改不同位元
            if (!_precheck(bad)) ++rejected;                               // 實際部署為 eth_call：不送交易
        }
        assertEq(rejected, 50);
        assertEq(uint256(reg.stateOf(good.pub[1], good.pub[2])), uint256(DECRegistry.State.NONE));
        assertTrue(_precheck(good));
        reg.confirmByDamage(good.pub[2], good, sigs);
        assertEq(uint256(reg.stateOf(good.pub[1], good.pub[2])), uint256(DECRegistry.State.CONFIRMED));
    }

    /// 閘道的預驗證：唯讀呼叫驗證器、設與合約相同的燃料上限（壞證明會吃光燃料，上限讓它快速失敗）
    function _precheck(Proof memory p) internal view returns (bool) {
        (bool ok, bytes memory ret) = address(ver).staticcall{gas: 400_000}(
            abi.encodeWithSelector(ver.verifyProof.selector, p.a, p.b, p.c, p.pub));
        return ok && ret.length == 32 && abi.decode(ret, (bool));
    }

    /// 失敗案例（沒有預驗證時）：20 個竄改封包直接上鏈，每個都被拒絕且燃料有上限；
    /// 鏈上狀態完全不受影響，誠實封包仍能確認——但這 20 筆的燃料由閘道支付，所以預驗證是必要的。
    function test_FloodWithoutPrevalidationIsCappedAndHonestStillConfirms() public {
        Proof memory good = _proof();
        bytes[] memory sigs = _damageSigs(good);
        uint256 total; uint256 worst;
        for (uint256 i; i < 20; ++i) {
            Proof memory bad = _proof();
            bad.c[0] ^= (i + 1);
            uint256 g = gasleft();
            vm.expectRevert(DECRegistry.BadProof.selector);
            reg.confirmByDamage(bad.pub[2], bad, sigs);
            uint256 used = g - gasleft();
            total += used;
            if (used > worst) worst = used;
        }
        emit log_named_uint("flood: 20 bad packets, total gas paid by gateway", total);
        emit log_named_uint("flood: worst single bad packet gas", worst);
        assertLt(worst, 600_000);
        reg.confirmByDamage(good.pub[2], good, sigs);                   // 洪水之後，誠實封包不受影響
        assertEq(uint256(reg.stateOf(good.pub[1], good.pub[2])), uint256(DECRegistry.State.CONFIRMED));
    }
}
