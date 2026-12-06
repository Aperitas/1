"""
接口输出格式辅助函数（避免多处返回结构不一致）。
"""
from datetime import datetime
from typing import Dict, List

from core import settings
from models.car.car import Cars
from utils.video_streams import parse_streams


def car_payload(car: Cars, map_ids: List[int], map_names: Dict[int, str]) -> dict :
    """ 车辆信息的标准输出结构（车列表 / 地图详情共用）

    在线判定：`last_heartbeat` 在 `settings.CAR_OFFLINE_SECONDS` 内才算在线。
    - `online`：是否在线（前端据此显示「离线 / 空闲 / 工作中…」）
    - `status_effective`：离线时强制为 0（关机），前端可直接用它替代 `status`
    - `offline_seconds`：距上次心跳多少秒（没有心跳为 null）
    """
    now = datetime.now()
    heartbeat = car.last_heartbeat
    offline_seconds = None
    if heartbeat is not None:
        try:
            offline_seconds = max(0, int((now - heartbeat).total_seconds()))
        except Exception:
            offline_seconds = None
    timeout = int(getattr(settings, "CAR_OFFLINE_SECONDS", 60))
    online = offline_seconds is not None and offline_seconds <= timeout
    status_value = int(car.status) if car.status is not None else 0

    return {
        "car_id" : car.id,
        "name" : car.name,
        "status" : status_value,
        "status_effective" : status_value if online else 0,
        "online" : online,
        "last_heartbeat" : heartbeat.strftime("%Y-%m-%dT%H:%M:%S") if heartbeat else None,
        "offline_seconds" : offline_seconds,
        "control_mode" : car.control_mode,
        "tracking_path_id" : car.tracking_path_id,
        "yaw" : car.yaw,
        "speed" : car.speed,
        "lon" : car.lon,
        "lat" : car.lat,
        # 局部点云坐标（车端在点云/栅格图中定位后上报；前端在点云图上画车用）
        "pc_map_id" : car.pc_map_id,
        "pc_x" : car.pc_x,
        "pc_y" : car.pc_y,
        "pc_z" : car.pc_z,
        "pc_roll" : car.pc_roll,
        "pc_pitch" : car.pc_pitch,
        "pc_yaw" : car.pc_yaw,
        "battery" : car.battery,
        "video_streams" : parse_streams(car.video_streams),
        # 3D 模型：前端在地图上按 pc_x/pc_y/pc_yaw 摆放模型时用
        "model_url" : car.model_url,
        "model_scale" : car.model_scale if car.model_scale is not None else 1.0,
        "model_roll_offset" : car.model_roll_offset if car.model_roll_offset is not None else 0.0,
        "model_pitch_offset" : car.model_pitch_offset if car.model_pitch_offset is not None else 0.0,
        "model_yaw_offset" : car.model_yaw_offset if car.model_yaw_offset is not None else 0.0,
        "model_file_size" : car.model_file_size,
        # 车端面板（前端通过 /api/cars/{id}/panel/* 代理操控；密码不下发，只给标记）
        "panel_url" : car.panel_url,
        "panel_ready" : bool(car.panel_url),
        "has_panel_auth" : bool(car.panel_auth),
        "map_ids" : map_ids,
        "maps" : [{"id" : mid,"name" : map_names.get(mid)} for mid in map_ids],
    }