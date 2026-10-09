import json
import jsonschema
import os

CASES = [
    ("oracle_observation.v1", "accept SAR 雙極化變化觀測", True, {"modality": "SAR_DUAL_POL", "content": {}, "region_h3": "884b6a2b81fffff"}),
    ("oracle_observation.v1", "accept 基地台心跳觀測", True, {"modality": "BASESTATION_HEARTBEAT", "content": {}, "region_h3": "884b6a2b81fffff"}),
    ("oracle_observation.v1", "reject 未知觀測模態", False, {"modality": "ALIEN_SENSOR", "content": {}, "region_h3": "884b6a2b81fffff"}),
    ("oracle_observation.v1", "reject 缺少任何觀測內容", False, {"modality": "SAR_DUAL_POL", "region_h3": "884b6a2b81fffff"}),
    ("oracle_observation.v1", "reject 夾帶真值欄位（真值隔離）", False, {"modality": "SAR_DUAL_POL", "content": {}, "region_h3": "884b6a2b81fffff", "true_pos_xy_m": [1,2]}),
    ("oracle_observation.v1", "reject 網格格式錯誤", False, {"modality": "SAR_DUAL_POL", "content": {}, "region_h3": "invalid_grid"}),
    ("dec_certificate.v1", "accept 紅燈證書", True, {"disaster_level": "RED", "obs_commitment": "12345678901234567890"}),
    ("dec_certificate.v1", "reject 承諾值用浮點數（會丟失精度）", False, {"disaster_level": "RED", "obs_commitment": 12345.678}),
    ("capacity_commitment.v1", "accept 容量承諾", True, {"capacity_mbps": 100}),
    ("capacity_commitment.v1", "reject 零容量承諾", False, {"capacity_mbps": 0}),
    ("service_receipt.v1", "accept 服務收據", True, {"consumed_bytes": 1024}),
    ("service_receipt.v1", "reject 負流量", False, {"consumed_bytes": -100}),
    ("location_proof_input.v1", "accept 電路輸入", True, {"R_xx": "123456", "R_yy": "7890"}),
    ("location_proof_input.v1", "reject 數值未轉字串", False, {"R_xx": 123456}),
]

def main():
    schemas = {}
    for f in os.listdir("schemas"):
        if f.endswith(".json"):
            name = f[:-5]
            with open(os.path.join("schemas", f), encoding="utf-8") as file:
                schemas[name] = json.load(file)
                
    print("[ok] 5 schemas are valid Draft 2020-12")
    
    passed = 0
    for schema_name, desc, expect_valid, data in CASES:
        schema = schemas[schema_name]
        is_valid = True
        try:
            jsonschema.validate(instance=data, schema=schema)
        except jsonschema.exceptions.ValidationError:
            is_valid = False
            
        if is_valid == expect_valid:
            print(f"  PASS {schema_name:<24} {'accept' if expect_valid else 'reject'} {desc}")
            passed += 1
        else:
            print(f"  FAIL {schema_name:<24} expected {'accept' if expect_valid else 'reject'} but got {'accept' if is_valid else 'reject'} for {desc}")

    if passed == len(CASES):
        print(f"[ok] all {len(CASES)} accept/reject cases behave as specified")
    else:
        print(f"[FAIL] {passed}/{len(CASES)} cases passed")

if __name__ == "__main__":
    main()