#!/usr/bin/env bash
# demo_run.sh — 實作影片用：依序執行本作品的關鍵程式（終端機實錄）
#
#   bash tools/demo_run.sh            每一步執行完，按 Enter 才進下一步（建議：可以邊錄邊停）
#   bash tools/demo_run.sh auto       自動進行，每步之間停 3 秒
#   bash tools/demo_run.sh 11         從第 11 步開始
#   bash tools/demo_run.sh list       只列出步驟
#
# 開始前會備份 out/ 與合約測試夾具，結束時自動還原：錄影不會改動構想書引用的正式結果。
set -u
cd "$(dirname "$0")/.." || exit 1
ROOT=$(pwd)
MODE=${1:-step}
START=1
[[ "$MODE" =~ ^[0-9]+$ ]] && START=$MODE && MODE=step
 
# 步驟：標題｜指令
STEPS=(
  "① 專案規模：本隊自行開發的程式碼｜find . \( -name '*.py' -o -name '*.sol' -o -name '*.circom' -o -name '*.js' \) -not -path './contracts/lib/*' -not -path './vendor/*' -not -path './contracts/out/*' -not -path './contracts/cache/*' -not -path '*/node_modules/*' | xargs wc -l | tail -1"
  "② 丹娜絲颱風官方災情時間序列（真實資料）｜python3 cases/danas/inspect_telecom.py"
  "③ CelesTrak 真實星座軌道健檢：OneWeb 與 Starlink｜python3 comms/tle_health.py"
  "④ 嘉南上空衛星可見性（SGP4 軌道傳播）｜python3 comms/visibility.py"
  "⑤ 座標轉換與鏈路預算驗證｜python3 comms/test_geo.py && python3 comms/test_link.py"
  "⑥ 丹娜絲真實 Sentinel-1 雷達變化偵測｜python3 cases/danas/sar_change.py"
  "⑦ 災變證書引擎：多源仲裁與證據判定表｜python3 oracle/dec_engine.py"
  "⑧ 智慧切換與分層調度：演算法性質測試｜python3 comms/test_s12.py"
  "⑨ 切換基準與位置證據三情境｜python3 comms/s12b_review.py"
  "⑩ 方向感知定點量化：20,000 組一致性｜python3 zk/test_fqs.py"
  "⑪ 真實雷達資料 → 零知識證明（Groth16）｜python3 zk/run_batch.py change_evidence out/cases/danas_sar_zk_batch.json"
  "⑫ 位置證明：8 類偽造攻擊｜python3 zk/run_batch.py location_proof zk/tests/adversarial_location.json"
  "⑬ 244 位元組證明封包＝兩則簡訊｜python3 edge/test_packet.py"
  "⑭ 地面閘道：預驗證、限流、壞封包洪泛｜python3 edge/test_gateway.py"
  "⑮ 鏈上災變證書合約（本地測試鏈 Foundry）｜(cd contracts && forge test -vv)"
  "⑯ 資料介面：JSON Schema 正反例｜python3 schemas/validate_schemas.py"
  "⑰ 構想書的每一個數字，都由程式輸出重現｜python3 proposal/numbers.py --check"
)
 
if [[ "$MODE" == "list" ]]; then
  for i in "${!STEPS[@]}"; do printf "%2d  %s\n" $((i + 1)) "${STEPS[$i]%%｜*}"; done; exit 0
fi
 
BK=/tmp/aether_demo_backup
rm -rf "$BK" && mkdir -p "$BK" && cp -r out "$BK/out" && cp -r contracts/test/fixtures "$BK/fixtures"
restore() {
  rm -rf out && cp -r "$BK/out" out
  rm -rf contracts/test/fixtures && cp -r "$BK/fixtures" contracts/test/fixtures
  printf "\n\033[2m（已還原 out/ 與合約測試夾具，正式結果不變）\033[0m\n"
}
trap restore EXIT
 
PROMPT="\033[1;32m${USER:-$(whoami)}@$(hostname)\033[0m:\033[1;34m~/$(basename "$ROOT")\033[0m$ "
typeit() { local s=$1 i; for ((i = 0; i < ${#s}; i++)); do printf "%s" "${s:i:1}"; sleep 0.035; done; }
 
clear
for i in "${!STEPS[@]}"; do
  n=$((i + 1)); ((n < START)) && continue
  title=${STEPS[$i]%%｜*}; cmd=${STEPS[$i]#*｜}
  shown=$cmd; [[ $n -eq 1 ]] && shown="find . -name '*.py' -o -name '*.sol' -o -name '*.circom' … | xargs wc -l | tail -1"
  printf "\n\033[1;36m━━━ %s ━━━\033[0m\n" "$title"
  printf "%b" "$PROMPT"; typeit "$shown"; sleep 0.4; printf "\n"
  eval "$cmd"
  rc=$?
  ((rc != 0)) && printf "\033[1;33m（這一步回傳 %d，請截圖給 Claude）\033[0m\n" "$rc"
  if [[ "$MODE" == "auto" ]]; then sleep 3; else printf "\n\033[2m[Enter 下一步]\033[0m"; read -r _; fi
done
printf "\n\033[1;32m全部完成。\033[0m\n"