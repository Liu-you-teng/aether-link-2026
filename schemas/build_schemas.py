import json
import os

SCHEMAS = {
    "oracle_observation.v1": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {
            "modality": {"enum": ["SAR_DUAL_POL", "BASESTATION_HEARTBEAT", "GNSS_R", "ISAC"]},
            "content": {"type": "object"},
            "region_h3": {"type": "string", "pattern": "^[89a-f][0-9a-f]{14}$"}
        },
        "required": ["modality", "content", "region_h3"],
        # 核心防禦：真值隔離！只要出現這兩個 key 必定擋下
        "propertyNames": {
            "not": {"enum": ["true_pos_xy_m", "ground_truth_targets"]}
        }
    },
    "dec_certificate.v1": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {
            "disaster_level": {"enum": ["RED", "YELLOW", "DISMISSED"]},
            "obs_commitment": {"type": "string", "pattern": "^[0-9]+$"} # 拒絕浮點數，必須是字串型態的大整數
        },
        "required": ["disaster_level", "obs_commitment"]
    },
    "capacity_commitment.v1": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {
            "capacity_mbps": {"type": "number", "exclusiveMinimum": 0} # 拒絕 0 或負數
        },
        "required": ["capacity_mbps"]
    },
    "service_receipt.v1": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {
            "consumed_bytes": {"type": "number", "minimum": 0} # 拒絕負流量
        },
        "required": ["consumed_bytes"]
    },
    "location_proof_input.v1": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        # 核心防禦：ZKP 輸入的所有 value 都必須轉成字串，防止 JS/SnarkJS 精度流失
        "patternProperties": {
            "^.*$": {"type": "string"}
        }
    }
}

def main():
    os.makedirs("schemas", exist_ok=True)
    names = []
    for name, schema in SCHEMAS.items():
        with open(f"schemas/{name}.json", "w", encoding="utf-8") as f:
            json.dump(schema, f, indent=2, ensure_ascii=False)
        names.append(name)
    print(f"wrote 5 schemas: {', '.join(sorted(names))}")

if __name__ == "__main__":
    main()