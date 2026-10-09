#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_dataset.py
UAV-ISAC 單目標 3D 雷達 + 視覺 測試資料集產生器 (JSON 介面規格 v1.2 3D 轉地面版)

執行方式 (lab-509, Ubuntu):
    python3 generate_dataset.py

輸出 (與本腳本同一資料夾):
    fusion_input_vision_only.json    僅視覺, 無雷達量測
    fusion_input_fixed_radar.json    視覺 + 固定品質雷達 (sigma_r = 0.8 m)
    fusion_input_dynamic_radar.json  視覺 + 動態雷達 (視覺中斷時 sigma_r = 0.25 m)
    eval_only_gt.json                真實軌跡 + CRN 亂數表 (禁止交給追蹤器)

Part 1 為 radar_3d_verified_prototype.py 原封不動整併的已驗證數學物件。
Part 2 為資料集產生器。
"""

# =====================================================================
# Part 1. 已驗證雷達數學物件 (逐字整併自 radar_3d_verified_prototype.py)
# =====================================================================
import math
import random
from typing import Tuple, List, Optional, Dict

Matrix3x3 = List[List[float]]
Vector3 = List[float]

def rot_z(psi: float) -> Matrix3x3:
    c, s = math.cos(psi), math.sin(psi)
    return [[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]

def rot_y(theta: float) -> Matrix3x3:
    c, s = math.cos(theta), math.sin(theta)
    return [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]

def rot_x(phi: float) -> Matrix3x3:
    c, s = math.cos(phi), math.sin(phi)
    return [[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]]

def matmul3(A: Matrix3x3, B: Matrix3x3) -> Matrix3x3:
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

def matvec3(R: Matrix3x3, v: Vector3) -> Vector3:
    return [sum(R[i][k] * v[k] for k in range(3)) for i in range(3)]

def transpose3(R: Matrix3x3) -> Matrix3x3:
    return [[R[j][i] for j in range(3)] for i in range(3)]

def euler_zyx_to_matrix(roll: float, pitch: float, yaw: float) -> Matrix3x3:
    """Z-Y-X 內旋歐拉角 (from -> to): R = R_z(yaw) * R_y(pitch) * R_x(roll)"""
    return matmul3(rot_z(yaw), matmul3(rot_y(pitch), rot_x(roll)))

class Radar3DForwardProjector:
    def __init__(
        self,
        uav_pos_w: Vector3,
        uav_rpy: Vector3,
        mount_offset_b: Vector3,
        mount_rpy: Vector3,
        fov_az_rad: float = math.radians(60.0),
        fov_el_rad: float = math.radians(45.0),
        min_grazing_deg: float = 2.0
    ):
        self.R_W_B = euler_zyx_to_matrix(*uav_rpy)
        self.R_B_S = euler_zyx_to_matrix(*mount_rpy)
        self.R_W_S = matmul3(self.R_W_B, self.R_B_S)
        self.R_S_W = transpose3(self.R_W_S)

        offset_w = matvec3(self.R_W_B, mount_offset_b)
        self.sensor_pos_w = [uav_pos_w[i] + offset_w[i] for i in range(3)]
        self.fov_az_half = fov_az_rad / 2.0
        self.fov_el_half = fov_el_rad / 2.0
        self.max_allowed_uz_world = -math.sin(math.radians(min_grazing_deg))

    def check_measurement_validity(self, r: float, az: float, el: float) -> Tuple[bool, str]:
        """檢查感測器 FoV 與世界座標射線是否確實朝向地面"""
        if r <= 0.0:
            return False, "invalid_range"
        if abs(az) > self.fov_az_half or abs(el) > self.fov_el_half:
            return False, "out_of_sensor_fov"

        u_s = [math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)]
        u_w = matvec3(self.R_W_S, u_s)
        if u_w[2] > self.max_allowed_uz_world:
            return False, "ray_not_pointing_downward_or_near_horizon"
        return True, "valid"

    def world_to_sensor_spherical(self, target_pos_w: Vector3) -> Tuple[float, float, float, bool, str]:
        """由世界三維真值計算感測器球面座標 (r, az, el) 與有效性狀態"""
        dw = [target_pos_w[i] - self.sensor_pos_w[i] for i in range(3)]
        ds = matvec3(self.R_S_W, dw)
        r = math.sqrt(ds[0]**2 + ds[1]**2 + ds[2]**2)
        if r < 1e-6:
            return 0.0, 0.0, 0.0, False, "zero_range"
        az = math.atan2(ds[1], ds[0])
        el = math.asin(max(-1.0, min(1.0, ds[2] / r)))
        is_valid, reason = self.check_measurement_validity(r, az, el)
        return r, az, el, is_valid, reason

    def project_with_covariance(
        self, r: float, az: float, el: float, sigma_r: float, sigma_az: float, sigma_el: float
    ) -> Optional[Dict]:
        """
        將 3D 球面量測 [r, az, el] 轉為世界地面座標 [x, y] 與僅含雷達量測誤差之 2x2 協方差矩陣
        """
        is_valid, reason = self.check_measurement_validity(r, az, el)
        if not is_valid:
            return None

        c_el, s_el = math.cos(el), math.sin(el)
        c_az, s_az = math.cos(az), math.sin(az)

        p_s = [r * c_el * c_az, r * c_el * s_az, r * s_el]
        ray_w = matvec3(self.R_W_S, p_s)
        pos_w = [self.sensor_pos_w[i] + ray_w[i] for i in range(3)]

        J_S = [
            [c_el * c_az, -r * c_el * s_az, -r * s_el * c_az],
            [c_el * s_az,  r * c_el * c_az, -r * s_el * s_az],
            [s_el,         0.0,              r * c_el]
        ]
        J_W = matmul3(self.R_W_S, J_S)

        var_vec = [sigma_r ** 2, sigma_az ** 2, sigma_el ** 2]
        Sigma_W = [[sum(J_W[i][k] * var_vec[k] * J_W[j][k] for k in range(3)) for j in range(3)] for i in range(3)]

        return {
            "pos_xy_m": [pos_w[0], pos_w[1]],
            "diag_world_z_m": pos_w[2],
            "meas_cov_R_xy_m2": [
                [Sigma_W[0][0], Sigma_W[0][1]],
                [Sigma_W[1][0], Sigma_W[1][1]]
            ]
        }

# =====================================================================
# Part 2. 資料集產生器
# =====================================================================
import json
import os
import sys

# ---------------- 2.1 情境常數 ----------------
SCHEMA_VERSION = "1.2-3d-spherical-forward"
SCENE_ID = "scene01"
MASTER_SEED = 42

DT_MS = 100
NUM_STEPS = 100

TARGET_ID = 1
TARGET_INIT_POS_W = [100.0, 20.0, 0.0]
TARGET_VEL_W = [5.0, 0.0, 0.0]

UAV_POS_W = [50.0, 10.0, 80.0]
UAV_RPY_RAD = [0.0, 0.05, 0.46]

RADAR_MOUNT_OFFSET_B = [0.2, 0.0, -0.1]
RADAR_MOUNT_RPY_RAD = [0.0, 0.523599, 0.0]
RADAR_FOV_AZ_EL_RAD = [1.047198, 0.785398]

VISION_OUTAGE_START_MS = 3000
VISION_OUTAGE_END_MS = 7000
SIGMA_VIS_M = 0.3

SIGMA_R_NOMINAL_M = 0.8
SIGMA_R_FOCUSED_M = 0.25
SIGMA_AZ_RAD = 0.0087
SIGMA_EL_RAD = 0.0087
RADAR_PD = 0.95
RADAR_BW_NOMINAL_MHZ = 40.0
RADAR_POWER_W = 4.0
RADAR_SNR_PLACEHOLDER_DB = 15.2

FLOAT_DECIMALS = 6

EXPERIMENTS = [
    {"name": "vision_only", "file": "fusion_input_vision_only.json", "radar_policy": "off"},
    {"name": "fixed_radar", "file": "fusion_input_fixed_radar.json", "radar_policy": "fixed"},
    {"name": "dynamic_radar", "file": "fusion_input_dynamic_radar.json", "radar_policy": "dynamic"},
]
GT_FILE = "eval_only_gt.json"

FORBIDDEN_KEYS_IN_FUSION = {
    "ground_truth_targets", "true_pos_xy_m", "true_vel_xy_m_s",
    "pre_sampled_standard_normals", "crn_seed_id", "gt_id",
}


# ---------------- 2.2 小工具 ----------------
def rnd(x: float) -> float:
    v = round(float(x), FLOAT_DECIMALS)
    return 0.0 if v == 0.0 else v


def rnd_list(xs: List[float]) -> List[float]:
    return [rnd(x) for x in xs]


def rnd_mat(M: List[List[float]]) -> List[List[float]]:
    return [rnd_list(row) for row in M]


def is_vision_available(t_ms: int) -> bool:
    return not (VISION_OUTAGE_START_MS <= t_ms <= VISION_OUTAGE_END_MS)


def true_target_state(t_ms: int) -> Tuple[Vector3, Vector3]:
    t_s = t_ms / 1000.0
    pos = [TARGET_INIT_POS_W[i] + TARGET_VEL_W[i] * t_s for i in range(3)]
    return pos, list(TARGET_VEL_W)


# ---------------- 2.3 CRN 亂數表 (整個情境只抽一次) ----------------
def presample_crn_table(seed: int, num_steps: int) -> List[Dict[str, float]]:
    """
    固定順序一次抽完所有步驟的基礎亂數:
    不論該步視覺是否中斷、雷達是否開啟, 每步都抽滿 6 個數,
    確保三組實驗讀取的是同一張表, 序列絕不錯位。
    """
    random.seed(seed)
    table = []
    for _ in range(num_steps):
        table.append({
            "z_vis_x": random.gauss(0.0, 1.0),
            "z_vis_y": random.gauss(0.0, 1.0),
            "z_rad_r": random.gauss(0.0, 1.0),
            "z_rad_az": random.gauss(0.0, 1.0),
            "z_rad_el": random.gauss(0.0, 1.0),
            "u_rad_det": random.random(),
        })
    return table


# ---------------- 2.4 雷達資源策略 ----------------
def select_sigma_r(policy: str, vision_available: bool) -> Optional[float]:
    if policy == "off":
        return None
    if policy == "fixed":
        return SIGMA_R_NOMINAL_M
    if policy == "dynamic":
        return SIGMA_R_NOMINAL_M if vision_available else SIGMA_R_FOCUSED_M
    raise ValueError("unknown radar policy: " + policy)


def bandwidth_for_sigma_r(sigma_r: float) -> float:
    """距離解析度 ~ c / (2B): sigma_r 與頻寬成反比 (placeholder 模型)"""
    return RADAR_BW_NOMINAL_MHZ * SIGMA_R_NOMINAL_M / sigma_r


# ---------------- 2.5 單步量測產生 ----------------
def make_vision_block(t_ms: int, truth_w: Vector3, z: Dict[str, float], last_vis_ms: int) -> Dict:
    if is_vision_available(t_ms):
        meas_x = truth_w[0] + SIGMA_VIS_M * z["z_vis_x"]
        meas_y = truth_w[1] + SIGMA_VIS_M * z["z_vis_y"]
        var = SIGMA_VIS_M ** 2
        detections = [{
            "det_id": "v_%d_0" % t_ms,
            "pos_xy_m": rnd_list([meas_x, meas_y]),
            "meas_cov_R_xy_m2": rnd_mat([[var, 0.0], [0.0, var]]),
        }]
        has_meas = True
    else:
        detections = []
        has_meas = False
    return {
        "coord_frame": "ground_2d_m",
        "has_visual_meas": has_meas,
        "time_since_visual_update_ms": int(t_ms - last_vis_ms),
        "detections": detections,
    }


def make_radar_blocks(
    t_ms: int, truth_w: Vector3, z: Dict[str, float], sigma_r: Optional[float],
    projector: Radar3DForwardProjector, status_log: Dict[str, int]
) -> Tuple[Dict, Dict]:
    measurements = []
    if sigma_r is None:
        status_log["radar_off"] = status_log.get("radar_off", 0) + 1
        control = {
            "model_status": "unverified_placeholder",
            "used_bw_mhz": 0.0,
            "used_power_w": 0.0,
            "beam_metrics": [],
        }
        return {"coord_frame": "ground_2d_m", "measurements": measurements}, control

    r_t, az_t, el_t, geom_ok, reason = projector.world_to_sensor_spherical(truth_w)
    if not geom_ok:
        status_log[reason] = status_log.get(reason, 0) + 1
    elif z["u_rad_det"] >= RADAR_PD:
        status_log["missed_detection"] = status_log.get("missed_detection", 0) + 1
    else:
        r_m = r_t + sigma_r * z["z_rad_r"]
        az_m = az_t + SIGMA_AZ_RAD * z["z_rad_az"]
        el_m = el_t + SIGMA_EL_RAD * z["z_rad_el"]
        proj = projector.project_with_covariance(r_m, az_m, el_m, sigma_r, SIGMA_AZ_RAD, SIGMA_EL_RAD)
        if proj is None:
            status_log["noisy_meas_outside_fov"] = status_log.get("noisy_meas_outside_fov", 0) + 1
        else:
            status_log["detected"] = status_log.get("detected", 0) + 1
            measurements.append({
                "meas_id": "r_%d_0" % t_ms,
                "sensor_spherical_r_az_el": rnd_list([r_m, az_m, el_m]),
                "pos_xy_m": rnd_list(proj["pos_xy_m"]),
                "diag_world_z_m": rnd(proj["diag_world_z_m"]),
                "meas_cov_R_xy_m2": rnd_mat(proj["meas_cov_R_xy_m2"]),
            })

    control = {
        "model_status": "unverified_placeholder",
        "used_bw_mhz": rnd(bandwidth_for_sigma_r(sigma_r)),
        "used_power_w": rnd(RADAR_POWER_W),
        "beam_metrics": [{
            "beam_index": 0,
            "placeholder_snr_db": rnd(RADAR_SNR_PLACEHOLDER_DB),
            "placeholder_pd": rnd(RADAR_PD),
            "placeholder_sigma_r_m": rnd(sigma_r),
            "placeholder_sigma_az_rad": rnd(SIGMA_AZ_RAD),
            "placeholder_sigma_el_rad": rnd(SIGMA_EL_RAD),
        }],
    }
    return {"coord_frame": "ground_2d_m", "measurements": measurements}, control


def make_static_headers() -> Tuple[Dict, Dict]:
    uav_pose = {
        "from_frame": "body_flu_m",
        "to_frame": "world_enu_m",
        "euler_sequence": "ZYX_intrinsic_rad",
        "pos_xyz_m": rnd_list(UAV_POS_W),
        "att_rpy_rad": rnd_list(UAV_RPY_RAD),
    }
    mount = {
        "from_frame": "sensor_flu_m",
        "to_frame": "body_flu_m",
        "euler_sequence": "ZYX_intrinsic_rad",
        "offset_xyz_m": rnd_list(RADAR_MOUNT_OFFSET_B),
        "mount_rpy_rad": rnd_list(RADAR_MOUNT_RPY_RAD),
        "fov_az_el_rad": rnd_list(RADAR_FOV_AZ_EL_RAD),
    }
    return uav_pose, mount


# ---------------- 2.6 整段情境產生 ----------------
def generate_experiment(policy: str, crn_table: List[Dict[str, float]],
                        projector: Radar3DForwardProjector) -> Tuple[List[Dict], Dict[str, int]]:
    frames = []
    status_log: Dict[str, int] = {}
    last_vis_ms = 0
    for k in range(NUM_STEPS):
        t_ms = k * DT_MS
        truth_w, _ = true_target_state(t_ms)
        z = crn_table[k]
        vis_ok = is_vision_available(t_ms)
        if vis_ok:
            last_vis_ms = t_ms
        uav_pose, mount = make_static_headers()
        vision_block = make_vision_block(t_ms, truth_w, z, last_vis_ms)
        sigma_r = select_sigma_r(policy, vis_ok)
        radar_block, control_block = make_radar_blocks(t_ms, truth_w, z, sigma_r, projector, status_log)
        frames.append({
            "schema_version": SCHEMA_VERSION,
            "timestamp_ms": t_ms,
            "frame_id": k,
            "vision_mode": "synthetic_ground_2d",
            "uav_pose_world": uav_pose,
            "radar_mount_body": mount,
            "vision_to_fusion": vision_block,
            "radar_to_fusion": radar_block,
            "radar_to_control": control_block,
        })
    return frames, status_log


def generate_ground_truth(crn_table: List[Dict[str, float]]) -> List[Dict]:
    frames = []
    for k in range(NUM_STEPS):
        t_ms = k * DT_MS
        pos_w, vel_w = true_target_state(t_ms)
        z = crn_table[k]
        frames.append({
            "timestamp_ms": t_ms,
            "crn_seed_id": "%s_seed%d_step%04d" % (SCENE_ID, MASTER_SEED, k),
            "pre_sampled_standard_normals": {
                "target_%d" % TARGET_ID: {key: rnd(z[key]) for key in
                                          ["z_vis_x", "z_vis_y", "z_rad_r", "z_rad_az", "z_rad_el", "u_rad_det"]}
            },
            "ground_truth_targets": [{
                "gt_id": TARGET_ID,
                "coord_frame": "ground_2d_m",
                "true_pos_xy_m": rnd_list(pos_w[:2]),
                "true_vel_xy_m_s": rnd_list(vel_w[:2]),
            }],
        })
    return frames


# ---------------- 2.7 純淨 JSON 輸出與自我驗證 ----------------
def write_strict_json(path: str, obj) -> None:
    text = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)
    json.loads(text)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")


def collect_keys(obj, acc: set) -> set:
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc.add(k)
            collect_keys(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            collect_keys(v, acc)
    return acc


def self_check(out_dir: str) -> None:
    loaded = {}
    for name in [e["file"] for e in EXPERIMENTS] + [GT_FILE]:
        with open(os.path.join(out_dir, name), "r", encoding="utf-8") as f:
            loaded[name] = json.loads(f.read())
        assert len(loaded[name]) == NUM_STEPS, name

    for e in EXPERIMENTS:
        keys = collect_keys(loaded[e["file"]], set())
        leak = keys & FORBIDDEN_KEYS_IN_FUSION
        assert not leak, "ground truth leaked into %s: %s" % (e["file"], leak)

    vo = loaded["fusion_input_vision_only.json"]
    fx = loaded["fusion_input_fixed_radar.json"]
    dy = loaded["fusion_input_dynamic_radar.json"]
    for k in range(NUM_STEPS):
        t_ms = k * DT_MS
        assert vo[k]["vision_to_fusion"] == fx[k]["vision_to_fusion"] == dy[k]["vision_to_fusion"], \
            "CRN broken: vision differs at step %d" % k
        assert vo[k]["radar_to_fusion"]["measurements"] == [], "vision_only has radar at step %d" % k
        if not is_vision_available(t_ms):
            v = fx[k]["vision_to_fusion"]
            assert v["has_visual_meas"] is False and v["detections"] == [], "outage broken at %d" % k
        else:
            assert fx[k]["radar_to_fusion"] == dy[k]["radar_to_fusion"], \
                "CRN broken: fixed/dynamic radar differ outside outage at step %d" % k
    print("[self-check] 4 files parse with json.loads, no GT leakage, outage and CRN alignment OK")


def main() -> int:
    out_dir = os.path.dirname(os.path.abspath(__file__))

    projector = Radar3DForwardProjector(
        uav_pos_w=UAV_POS_W,
        uav_rpy=UAV_RPY_RAD,
        mount_offset_b=RADAR_MOUNT_OFFSET_B,
        mount_rpy=RADAR_MOUNT_RPY_RAD,
        fov_az_rad=RADAR_FOV_AZ_EL_RAD[0],
        fov_el_rad=RADAR_FOV_AZ_EL_RAD[1],
    )

    crn_table = presample_crn_table(MASTER_SEED, NUM_STEPS)

    for e in EXPERIMENTS:
        frames, status_log = generate_experiment(e["radar_policy"], crn_table, projector)
        write_strict_json(os.path.join(out_dir, e["file"]), frames)
        print("[write] %-34s radar status: %s" % (e["file"], dict(sorted(status_log.items()))))

    write_strict_json(os.path.join(out_dir, GT_FILE), generate_ground_truth(crn_table))
    print("[write] %s" % GT_FILE)

    self_check(out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
