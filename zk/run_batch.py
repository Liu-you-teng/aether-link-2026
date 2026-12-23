#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_batch.py — S7 批次零知識證明：逐筆產生 witness → Groth16 證明 → 驗證，並與 Python 參考判定比對
 
每一筆測試向量都附有 expected_int_decision（fqs.py 整數判定的「標準答案」）。
本程式用 snarkjs CLI 實際跑一遍，確認電路的接受/拒絕與標準答案完全一致。
  - 判定不通過的輸入，在 witness 階段就會因約束不成立而失敗 → 拒絕（無法產生證明）
  - 判定通過的輸入，必須能產生證明且驗證通過 → 接受
 
執行：
  python3 zk/run_batch.py location_proof out/exp/location_proof_zk_batch.json
  python3 zk/run_batch.py location_proof zk/tests/adversarial_location.json
 
輸出：<輸入檔名>.results.json（含公開訊號與 Solidity calldata，供 S8 合約測試使用）
需要：snarkjs CLI（npm i -g snarkjs）、S4 編譯產物、S5 信任設定產物
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "out", "zk")
 
 
def sh(args):
    p = subprocess.run(args, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")
 
 
# 電路中各道檢查的名稱 → 白話說明（用來解讀 witness 失敗時是哪一道檢查擋下的）
CHECK_NAMES = {
    "rDx": "位移 dx 超出範圍", "rDy": "位移 dy 超出範圍", "rXy": "R_xy 超出範圍",
    "fXx": "R_xx 低於政策下限", "fYy": "R_yy 低於政策下限",
    "cXx": "R_xx 超過政策上限", "cYy": "R_yy 超過政策上限",
    "rDet": "協方差非正定", "rDiff": "判定式不成立",
}
 
 
def explain_failure(text):
    """把 snarkjs 的錯誤訊息翻成「哪一道檢查擋下」；行號對照使用者本機的電路原始碼"""
    if "Too many values" in text or "Not enough values" in text:
        m = re.search(r"(Too many|Not enough) values for input signal (\w+)", text)
        return "輸入欄位不符電路介面（%s）" % (m.group(2) if m else "?")
    m = re.search(r"MahalanobisGate_\d+ line: (\d+)", text)
    if m:
        try:
            with open(os.path.join(HERE, "circuits", "mahalanobis_gate.circom"), encoding="utf-8") as f:
                line = f.readlines()[int(m.group(1)) - 1]
            c = re.search(r"component\s+(\w+)", line)
            if c:
                return "擋於 %s" % CHECK_NAMES.get(c.group(1), c.group(1))
        except (OSError, IndexError):
            pass
        return "約束不成立（電路第 %s 行）" % m.group(1)
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1][:100] if lines else "unknown error"
 
 
def prove_one(circuit, inp, work):
    wasm = os.path.join(OUT, circuit + "_js", circuit + ".wasm")
    zkey = os.path.join(OUT, circuit + ".zkey")
    vkey = os.path.join(OUT, circuit + ".vkey.json")
    fin, fw, fp, fpub = (os.path.join(work, n) for n in ("input.json", "w.wtns", "proof.json", "public.json"))
    with open(fin, "w") as f:
        json.dump(inp, f)
    t0 = time.perf_counter()
    code, log = sh(["snarkjs", "wtns", "calculate", wasm, fin, fw])
    if code != 0 or not os.path.exists(fw):
        return {"accepted": False, "error": explain_failure(log), "ms": round((time.perf_counter() - t0) * 1000)}
    code, log = sh(["snarkjs", "groth16", "prove", zkey, fw, fp, fpub])
    if code != 0:
        return {"accepted": False, "error": "prove failed: " + explain_failure(log), "ms": round((time.perf_counter() - t0) * 1000)}
    code, log = sh(["snarkjs", "groth16", "verify", vkey, fpub, fp])
    ok = code == 0 and "OK" in log
    ms = round((time.perf_counter() - t0) * 1000)
    with open(fpub) as f:
        pub = json.load(f)
    code, cd = sh(["snarkjs", "zkey", "export", "soliditycalldata", fpub, fp])
    return {"accepted": ok, "ms": ms, "publicSignals": pub, "calldata": cd.strip() if code == 0 else None,
            "error": None if ok else "verify failed"}
 
 
def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    circuit, path = sys.argv[1], sys.argv[2]
    if shutil.which("snarkjs") is None:
        sys.exit("snarkjs CLI not found (npm i -g snarkjs)")
    with open(path, encoding="utf-8") as f:
        items = json.load(f)
    results, mismatch = [], 0
    work = tempfile.mkdtemp(prefix="aether_s7_")
    try:
        print("%-44s %-6s %-6s %7s  %s" % ("case", "expect", "zk", "ms", "note"))
        for it in items:
            r = prove_one(circuit, it["input"], work)
            r["id"] = it["id"]
            results.append(r)
            ok = r["accepted"] == it["expected_int_decision"]
            mismatch += not ok
            note = it.get("desc") or ("d2=%.3f" % it["float_d2"] if "float_d2" in it else "")
            if not r["accepted"] and r.get("error"):
                note = (note + " | " if note else "") + r["error"]
            print("%-44s %-6s %-6s %7d  %s%s" % (it["id"][:44], it["expected_int_decision"], r["accepted"], r["ms"],
                                                note[:90], "" if ok else "   <-- MISMATCH"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    dst = path[:-5] + ".results.json" if path.endswith(".json") else path + ".results.json"
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    acc = [r["ms"] for r in results if r["accepted"]]
    print("summary: %d cases, %d accepted, %d rejected, mismatch=%d, mean prove+verify %.0f ms (accepted)"
          % (len(results), len(acc), len(results) - len(acc), mismatch, sum(acc) / max(1, len(acc))))
    print("wrote", os.path.relpath(dst, ROOT))
    if mismatch:
        sys.exit(1)
    print("[ok] circuit decisions match the Python integer reference")
 
 
if __name__ == "__main__":
    main()