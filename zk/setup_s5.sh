#!/usr/bin/env bash
# S5：信任設定（開發測試用，單方貢獻）→ zkey、vkey、Solidity Verifier
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=out/zk
mkdir -p $OUT contracts/src/verifiers
rnd() { head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'; }

# ---- 第一階段：通用原料（2^12 = 4096 ≥ 電路約束 1857 條）----
if [ ! -f $OUT/pot12_final.ptau ]; then
  snarkjs powersoftau new bn128 12 $OUT/pot12_0000.ptau
  snarkjs powersoftau contribute $OUT/pot12_0000.ptau $OUT/pot12_0001.ptau --name="aether-dev" -e="$(rnd)"
  snarkjs powersoftau prepare phase2 $OUT/pot12_0001.ptau $OUT/pot12_final.ptau
fi

# ---- 第二階段：每個電路一顆專屬印章 ----
for C in location_proof change_evidence; do
  NAME=$( [ $C = location_proof ] && echo LocationProofVerifier || echo ChangeEvidenceVerifier )
  snarkjs groth16 setup $OUT/$C.r1cs $OUT/pot12_final.ptau $OUT/${C}_0000.zkey
  snarkjs zkey contribute $OUT/${C}_0000.zkey $OUT/$C.zkey --name="aether-phase2" -e="$(rnd)"
  snarkjs zkey verify $OUT/$C.r1cs $OUT/pot12_final.ptau $OUT/$C.zkey
  snarkjs zkey export verificationkey $OUT/$C.zkey $OUT/$C.vkey.json
  snarkjs zkey export solidityverifier $OUT/$C.zkey contracts/src/verifiers/$NAME.sol
  sed -i "s/contract Groth16Verifier/contract $NAME/" contracts/src/verifiers/$NAME.sol
  rm -f $OUT/${C}_0000.zkey
done
echo "=== S5 done ==="
ls -la $OUT/*.zkey $OUT/*.vkey.json contracts/src/verifiers/
