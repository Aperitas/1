# -*- coding: utf-8 -*-
"""车辆轨迹记录（进程内存储）

给「记录车辆实际走过的线路」用：

    POST /api/cars/{id}/trace/start   → 开始记录（指定 map_id，默认车当前的 pc_map_id）
    期间 /report/car_status 每收到一次位姿，就由 report.py 调 trace_store.append(...)
    POST /api/cars/{id}/trace/stop    → 结束，返回（抽稀后的）点列，可选直接落成一条路线

只放内存：记录是「边跑边记」的短操作（几分钟~几十分钟），进程重启丢一次可以接受。
多点抽取（min_dist 抽稀、静止点合并、点数上限）都在 stop 时做。
"""
import threading
import time
from math import hypot
from typing import Dict, List, Optional, Tuple

# 单条轨迹最多存多少个原始点（0.5s 一个 → 2 小时 ~ 14400 个）；超了就不再追加
MAX_RAW_POINTS = 60000


class TraceStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._recs: Dict[int, dict] = {}

    # ---------------- 对外的记录控制 ----------------
    def start(self, car_id: int, map_id: Optional[int] = None) -> Tuple[Optional[dict], Optional[str]]:
        with self._lock:
            if car_id in self._recs:
                rec = self._recs[car_id]
                return None, "该车已在记录轨迹（map_id=%s，已记录 %d 点），请先 stop" % (
                    rec.get("map_id"), len(rec.get("points") or []))
            rec = {"car_id": car_id, "map_id": map_id, "started_at": time.time(), "points": []}
            self._recs[car_id] = rec
            return dict(rec), None

    def stop(self, car_id: int) -> Optional[dict]:
        with self._lock:
            return self._recs.pop(car_id, None)

    def status(self, car_id: int) -> dict:
        with self._lock:
            rec = self._recs.get(car_id)
            if not rec:
                return {"recording": False, "car_id": car_id}
            pts = rec.get("points") or []
            return {
                "recording": True,
                "car_id": car_id,
                "map_id": rec.get("map_id"),
                "started_at": rec.get("started_at"),
                "duration": round(time.time() - float(rec.get("started_at") or time.time()), 1),
                "count": len(pts),
                "last": pts[-1] if pts else None,
            }

    # ---------------- 由 /report/car_status 调用 ----------------
    def append(self, car_id: int, x, y, yaw=None, map_id=None, t=None) -> bool:
        """追加一个位姿点。返回是否真的记下了。"""
        if x is None or y is None:
            return False
        with self._lock:
            rec = self._recs.get(car_id)
            if not rec:
                return False
            # 记录时指定的地图 vs 这次上报的 pc_map_id：不一致的点不要（跑偏/换图了）
            if rec.get("map_id") is not None and map_id is not None and rec["map_id"] != map_id:
                return False
            if rec.get("map_id") is None and map_id is not None:
                rec["map_id"] = map_id
            pts = rec["points"]
            if len(pts) >= MAX_RAW_POINTS:
                return False
            pts.append({
                "t": round(float(t) if t is not None else time.time(), 3),
                "x": round(float(x), 3),
                "y": round(float(y), 3),
                "yaw": None if yaw is None else round(float(yaw), 2),
            })
            return True

    def reset(self):
        with self._lock:
            self._recs.clear()


# ---------------- 抽稀 / 平滑（stop 时用） ----------------
def thin_points(points: List[dict], min_dist: float = 0.3,
                max_points: int = 2000) -> List[dict]:
    """按距离抽稀：
        1) 相邻保留点距离 < min_dist 的丢掉（等价于去静止点/重复点）
        2) 点太多时再按等间隔抽到 max_points（首尾保留）
    """
    pts = [p for p in (points or []) if p.get("x") is not None and p.get("y") is not None]
    if not pts:
        return []
    kept = [pts[0]]
    last = pts[0]
    for p in pts[1:]:
        if hypot(p["x"] - last["x"], p["y"] - last["y"]) >= max(0.0, float(min_dist)):
            kept.append(p)
            last = p
    # 终点点离最后保留点太近就没意义，但保证“终点”在 (可选)
    if len(kept) == 1 and len(pts) > 1:
        kept.append(pts[-1])
    if max_points and len(kept) > max_points:
        step = (len(kept) - 1) / float(max_points - 1)
        idxs = sorted({int(round(i * step)) for i in range(max_points - 1)} | {len(kept) - 1})
        kept = [kept[i] for i in idxs]
    return kept


trace_store = TraceStore()
