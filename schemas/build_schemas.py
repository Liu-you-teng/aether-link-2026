#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_schemas.py — 產生 AETHER-LINK 穹頂鏈的跨模組 JSON Schema（Draft 2020-12）
 
執行：python3 schemas/build_schemas.py
輸出：schemas/*.v1.json（5 份）
 
  oracle_observation.v1     單一物理觀測（預言機輸入）
  dec_certificate.v1        災變事件證書（分級：黃燈/紅燈/駁回）
  capacity_commitment.v1    韌性容量承諾（交易所掛單）
  service_receipt.v1        災時服務收據（雙簽雜湊鏈）
  location_proof_input.v1   位置證明電路輸入（FQS v1 量化後）
"""
import json
import os
 
HERE = os.path.dirname(os.path.abspath(__file__))
DRAFT = "https://json-schema.org/draft/2020-12/schema"
BASE = "https://aether-link.tw/schemas/"
 
# ---------------------------------------------------------------- 共用型別
DEC_STR = {"type": "string", "pattern": "^-?[0-9]+$",
           "description": "十進位整數字串（避免 JavaScript 超過 2^53 的精度流失）"}
CELL = {"type": "string", "pattern": "^TW-[0-9]{5}-[0-9]{5}$",
        "description": "0.01° 網格索引：TW-<lat*100>-<lon*100>，約 1.1 km"}
PARTY = {"type": "string", "pattern": "^[A-Z0-9_-]{1,16}$",
         "description": "參與者代碼（模擬中以 A/B/C 匿名；衛星業者如 LEO1、D2D1）"}
HEX = {"type": "string", "pattern": "^0x[0-9a-fA-F]*$"}
MAT2 = {"type": "array", "minItems": 2, "maxItems": 2,
        "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number"}}}
VEC2 = {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number"}}
 
MODALITIES = ["sar", "optical", "gnssr", "bts_heartbeat", "uav_isac", "gnss_selfreport", "night_lights"]
FEATURES = ["sar_backscatter_change_db", "optical_ndvi_drop", "gnssr_sigma0_db",
            "heartbeat_gap_s", "uav_terrain_anomaly", "night_light_ratio"]
 
 
def obj(title, required, properties, **extra):
    s = {"title": title, "type": "object", "additionalProperties": False,
         "required": required, "properties": properties}
    s.update(extra)
    return s
 
 
SCHEMAS = {
    "oracle_observation.v1": obj(
        "單一物理觀測（預言機輸入）",
        ["schema", "obs_id", "modality", "source_id", "t_s", "cell_id", "quality"],
        {
            "schema": {"const": "oracle_observation.v1"},
            "obs_id": {"type": "string"},
            "modality": {"enum": MODALITIES},
            "source_id": {"type": "string",
                          "description": "觀測者識別，例如 S1A、S2B、TRITON、VIIRS-DNB、BTS-A-001、UAV-07"},
            "t_s": {"type": "integer", "minimum": 0, "description": "UNIX 秒"},
            "cell_id": CELL,
            # 位置型觀測（UAV-ISAC、GNSS 自報）
            "anchor_llh": {**VEC2, "minItems": 3, "maxItems": 3,
                           "description": "相對座標錨點 [lat_deg, lon_deg, h_m]"},
            "delta_enu_m": {**VEC2, "description": "相對錨點之 ENU 位移（m）"},
            "cov_xy_m2": {**MAT2, "description": "位置協方差（m²），對稱正定"},
            # 變化型觀測（SAR 雙極化）
            "change_vec": {**VEC2, "description": "2D 變化向量，如 SAR [ΔVV, ΔVH]（dB）"},
            "change_cov": {**MAT2, "description": "變化向量協方差（dB²）"},
            # 純量特徵（心跳、光學、GNSS-R、夜光、UAV）
            "feature": obj("純量特徵", ["name", "value", "sigma"], {
                "name": {"enum": FEATURES},
                "value": {"type": "number"},
                "baseline": {"type": "number"},
                "sigma": {"type": "number", "exclusiveMinimum": 0},
            }),
            "quality": obj("資料品質", ["valid"], {
                "valid": {"type": "boolean"},
                "reason": {"type": "string"},
                "cloud_fraction": {"type": "number", "minimum": 0, "maximum": 1},
                "incidence_deg": {"type": "number"},
            }),
            "source_sig": HEX,
        },
        anyOf=[{"required": ["delta_enu_m", "cov_xy_m2", "anchor_llh"]},
               {"required": ["change_vec", "change_cov"]},
               {"required": ["feature"]}],
    ),
    "dec_certificate.v1": obj(
        "災變事件證書（分級）",
        ["schema", "cell_id", "epoch", "state", "evidence", "k_required", "k_passed", "obs_commitment"],
        {
            "schema": {"const": "dec_certificate.v1"},
            "cell_id": CELL,
            "epoch": {"type": "integer", "minimum": 0, "description": "結算時段索引（小時）"},
            "state": {"enum": ["NORMAL", "SUSPECTED", "CONFIRMED", "REJECTED", "RECOVERED"]},
            "evidence": {"type": "array", "items": obj("單項證據", ["modality", "obs_id", "statistic", "threshold", "pass"], {
                "modality": {"enum": MODALITIES},
                "obs_id": {"type": "string"},
                "statistic": {"type": "number", "description": "Mahalanobis d² 或標準化變化量"},
                "threshold": {"type": "number"},
                "pass": {"type": "boolean"},
                "tier": {"enum": ["fast", "arbiter"]},
            })},
            "k_required": {"type": "integer", "minimum": 1},
            "k_passed": {"type": "integer", "minimum": 0},
            "obs_commitment": DEC_STR,
            "culprit": PARTY,
            "proof_ref": {"type": "string"},
        },
    ),
    "capacity_commitment.v1": obj(
        "韌性容量承諾（交易所掛單）",
        ["schema", "provider", "cell_id", "capacity_mbps", "window", "premium_ntd_per_mbps_month", "bond_ntd"],
        {
            "schema": {"const": "capacity_commitment.v1"},
            "provider": PARTY,
            "cell_id": CELL,
            "capacity_mbps": {"type": "number", "exclusiveMinimum": 0},
            "window": obj("承諾期間", ["start_s", "end_s"],
                          {"start_s": {"type": "integer"}, "end_s": {"type": "integer"}}),
            "premium_ntd_per_mbps_month": {"type": "number", "minimum": 0},
            "bond_ntd": {"type": "number", "minimum": 0},
            "service_rate_ntd_per_gb": {"type": "number", "minimum": 0},
        },
    ),
    "service_receipt.v1": obj(
        "災時服務收據（雙簽雜湊鏈）",
        ["schema", "seq", "host", "home", "subscriber_ref", "cell_id", "t_start_s", "t_end_s",
         "bytes", "prev_hash", "host_sig"],
        {
            "schema": {"const": "service_receipt.v1"},
            "seq": {"type": "integer", "minimum": 0},
            "host": PARTY,
            "home": PARTY,
            "subscriber_ref": HEX,
            "cell_id": CELL,
            "t_start_s": {"type": "integer"},
            "t_end_s": {"type": "integer"},
            "bytes": {"type": "integer", "minimum": 0},
            "prev_hash": HEX,
            "host_sig": HEX,
            "credential_sig": HEX,
            "location_proof_ref": {"type": "string"},
        },
    ),
    "location_proof_input.v1": obj(
        "位置證明電路輸入（FQS v1 量化後，全部為十進位字串）",
        ["dx", "dy", "rxx", "rxy", "ryy", "salt", "tauQ", "covFloor", "covCap", "cellKey", "epoch"],
        {k: DEC_STR for k in ["dx", "dy", "rxx", "rxy", "ryy", "salt",
                              "tauQ", "covFloor", "covCap", "cellKey", "epoch"]},
    ),
}
 
 
def main():
    for name, body in SCHEMAS.items():
        doc = {"$schema": DRAFT, "$id": BASE + name + ".json", **body}
        with open(os.path.join(HERE, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print("wrote", len(SCHEMAS), "schemas:", ", ".join(sorted(SCHEMAS)))
 
 
if __name__ == "__main__":
    main()