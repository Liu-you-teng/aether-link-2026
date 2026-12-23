# -*- coding: utf-8 -*-
"""
proof_packet.py — V1 證明封包：把 Groth16 證明壓成 244 位元組，經 D2D 簡訊等窄頻衛星鏈路送出災區
 
為什麼要壓縮：EVM 需要的未壓縮證明 A(64)+B(128)+C(64) = 256 B，再加公開訊號 96 B、簽章 65 B 已超過 400 B。
BN254 曲線點只需存 x 座標與 1 個符號位元（y 可由曲線方程式解回），證明縮為 128 B；
公開訊號依實際位寬縮短（cellKey 40 bit、epoch 64 bit），整包 244 B = 兩則串接簡訊（每則酬載 134 B）。
 
封包格式 v1（big-endian）
  [0]       magic 0xAE
  [1]       高 4 bit 版本 = 1；低 4 bit 類型（1 = change_evidence、2 = location_proof）
  [2:7]     cellKey（40 bit，fqs.cell_key）
  [7:15]    epoch（64 bit）
  [15:47]   commitment（Poseidon 承諾，公開訊號 0）
  [47:79]   A ∈ G1 壓縮（x；bit255 = y 奇偶、bit254 = 無窮遠點）
  [79:143]  B ∈ G2 壓縮（x.c1 ‖ x.c0；x.c1 的 bit255 = y 符號、bit254 = 無窮遠點）
  [143:175] C ∈ G1 壓縮
  [175:240] 觀測者 ECDSA 簽章 r‖s‖v（65 B；無簽章時全 0）
  [240:244] CRC-32（只防傳輸錯誤；防偽靠零知識證明與簽章）
 
解壓需在 Fp 與 Fp2 開平方根（p ≡ 3 mod 4，Adj & Rodríguez-Henríquez 2012 演算法 9）；
解回的點一律檢查在曲線上，否則拒收。
"""
import struct
import zlib
 
P = 21888242871839275222246405745257275088696311157297823662689037894645226208583   # BN254 基體
R = 21888242871839275222246405745257275088548364400416034343698204186575808495617   # 純量體（公開訊號 < R）
MAGIC, VERSION = 0xAE, 1
TYPES = {"change_evidence": 1, "location_proof": 2}
SIZE = 244
SMS_PAYLOAD = 134                     # 8-bit 簡訊 140 B − 串接標頭 6 B
FLAG_SIGN, FLAG_INF = 1 << 255, 1 << 254
 
 
class PacketError(ValueError):
    pass
 
 
# ---------------------------------------------------------------- Fp2 = Fp[i]/(i²+1)
def f2_add(a, b):
    return ((a[0] + b[0]) % P, (a[1] + b[1]) % P)
 
 
def f2_mul(a, b):
    return ((a[0] * b[0] - a[1] * b[1]) % P, (a[0] * b[1] + a[1] * b[0]) % P)
 
 
def f2_pow(a, e):
    out, base = (1, 0), a
    while e:
        if e & 1:
            out = f2_mul(out, base)
        base = f2_mul(base, base)
        e >>= 1
    return out
 
 
def f2_inv(a):
    n = pow((a[0] * a[0] + a[1] * a[1]) % P, P - 2, P)
    return (a[0] * n % P, (-a[1]) * n % P)
 
 
B1 = 3
B2 = f2_mul((3, 0), f2_inv((9, 1)))   # 扭曲曲線係數 3 / (9 + i)
 
 
def g1_on_curve(x, y):
    return (y * y - x * x * x - B1) % P == 0
 
 
def g2_on_curve(x, y):
    return f2_add(f2_mul(y, y), tuple((-v) % P for v in f2_add(f2_mul(f2_mul(x, x), x), B2))) == (0, 0)
 
 
def sqrt_fp(a):
    y = pow(a, (P + 1) // 4, P)
    return y if y * y % P == a % P else None
 
 
def sqrt_fp2(a):
    a1 = f2_pow(a, (P - 3) // 4)
    alpha = f2_mul(f2_mul(a1, a1), a)
    a0 = f2_mul((alpha[0], (-alpha[1]) % P), alpha)            # alpha^p · alpha（Frobenius = 共軛）
    if a0 == (P - 1, 0):
        return None
    x0 = f2_mul(a1, a)
    if alpha == (P - 1, 0):
        x = f2_mul((0, 1), x0)
    else:
        x = f2_mul(f2_pow(f2_add((1, 0), alpha), (P - 1) // 2), x0)
    return x if f2_mul(x, x) == (a[0] % P, a[1] % P) else None
 
 
def g2_sign(y):
    """y 的符號位元：y.c1 ≠ 0 時取 y.c1 奇偶，否則取 y.c0 奇偶。"""
    return (y[1] & 1) if y[1] else (y[0] & 1)
 
 
# ---------------------------------------------------------------- 點壓縮
def g1_compress(x, y):
    if x == 0 and y == 0:
        return FLAG_INF.to_bytes(32, "big")
    if not g1_on_curve(x, y):
        raise PacketError("G1 point not on curve")
    return (x | (FLAG_SIGN if y & 1 else 0)).to_bytes(32, "big")
 
 
def g1_decompress(b):
    v = int.from_bytes(b, "big")
    if v & FLAG_INF:
        return 0, 0
    x = v & ~(FLAG_SIGN | FLAG_INF)
    if x >= P:
        raise PacketError("G1 x out of field")
    y = sqrt_fp((x * x * x + B1) % P)
    if y is None:
        raise PacketError("G1 x not on curve")
    if (y & 1) != bool(v & FLAG_SIGN):
        y = P - y
    return x, y
 
 
def g2_compress(x, y):
    """x, y 為 (c0, c1)。"""
    if x == (0, 0) and y == (0, 0):
        return FLAG_INF.to_bytes(32, "big") + bytes(32)
    if not g2_on_curve(x, y):
        raise PacketError("G2 point not on curve")
    hi = x[1] | (FLAG_SIGN if g2_sign(y) else 0)
    return hi.to_bytes(32, "big") + x[0].to_bytes(32, "big")
 
 
def g2_decompress(b):
    hi, lo = int.from_bytes(b[:32], "big"), int.from_bytes(b[32:], "big")
    if hi & FLAG_INF:
        return (0, 0), (0, 0)
    x = (lo, hi & ~(FLAG_SIGN | FLAG_INF))
    if x[0] >= P or x[1] >= P:
        raise PacketError("G2 x out of field")
    y = sqrt_fp2(f2_add(f2_mul(f2_mul(x, x), x), B2))
    if y is None:
        raise PacketError("G2 x not on curve")
    if g2_sign(y) != bool(hi & FLAG_SIGN):
        y = ((-y[0]) % P, (-y[1]) % P)
    return x, y
 
 
# ---------------------------------------------------------------- snarkjs Solidity calldata ⇄ 封包
def from_calldata(calldata):
    """snarkjs soliditycalldata 字串 → (A, B, C, pub)。B 在 calldata 中為 [[x.c1, x.c0], [y.c1, y.c0]]。"""
    import json
    a, b, c, pub = json.loads("[" + calldata + "]")
    h = lambda s: int(s, 16)  # noqa: E731
    A = (h(a[0]), h(a[1]))
    B = ((h(b[0][1]), h(b[0][0])), (h(b[1][1]), h(b[1][0])))
    C = (h(c[0]), h(c[1]))
    return A, B, C, [h(x) for x in pub]
 
 
def to_calldata_ints(A, B, C, pub):
    """→ Solidity verifyProof 參數順序（十進位整數）：pA, pB（c1 在前）, pC, pub。"""
    return ([A[0], A[1]], [[B[0][1], B[0][0]], [B[1][1], B[1][0]]], [C[0], C[1]], list(pub))
 
 
def encode(kind, A, B, C, pub, sig=b""):
    commitment, cell_key, epoch = pub
    if not (0 <= cell_key < 1 << 40 and 0 <= epoch < 1 << 64 and 0 <= commitment < R):
        raise PacketError("public signal out of range")
    if sig and len(sig) != 65:
        raise PacketError("signature must be 65 bytes")
    body = bytes([MAGIC, (VERSION << 4) | TYPES[kind]]) + cell_key.to_bytes(5, "big") + struct.pack(">Q", epoch) \
        + commitment.to_bytes(32, "big") + g1_compress(*A) + g2_compress(*B) + g1_compress(*C) + (sig or bytes(65))
    pkt = body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    assert len(pkt) == SIZE
    return pkt
 
 
def decode(pkt):
    if len(pkt) != SIZE:
        raise PacketError("bad length %d" % len(pkt))
    body, crc = pkt[:-4], struct.unpack(">I", pkt[-4:])[0]
    if zlib.crc32(body) & 0xFFFFFFFF != crc:
        raise PacketError("CRC mismatch")
    if body[0] != MAGIC or body[1] >> 4 != VERSION:
        raise PacketError("bad magic/version")
    kind = {v: k for k, v in TYPES.items()}.get(body[1] & 0x0F)
    if kind is None:
        raise PacketError("unknown type")
    cell_key = int.from_bytes(body[2:7], "big")
    epoch = struct.unpack(">Q", body[7:15])[0]
    commitment = int.from_bytes(body[15:47], "big")
    A = g1_decompress(body[47:79]); B = g2_decompress(body[79:143]); C = g1_decompress(body[143:175])
    sig = body[175:240]
    return {"kind": kind, "A": A, "B": B, "C": C, "pub": [commitment, cell_key, epoch],
            "sig": None if sig == bytes(65) else sig}
 
 
def sms_segments(n_bytes=SIZE):
    return -(-n_bytes // SMS_PAYLOAD)