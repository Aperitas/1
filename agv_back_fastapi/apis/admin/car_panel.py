"""车端面板反向代理

前端（Web 管理后台）不直连车端面板端口，而是统一走这里：

    浏览器 ──► /api/cars/{car_id}/panel/api/teleop/cmd ──► {panel_url}/api/teleop/cmd

好处：
- 前端只认后端 base_url，**鉴权统一**（JWT），车端面板端口不必暴露给每个客户端；
- 后端可记录「谁在什么时候遥控了哪台车」（敏感操作留痕）；
- 多台车只是 `panel_url` 不同，前端代码不用改。

面板地址在车辆的 `panel_url` / `panel_auth` 字段（用 `PUT /api/cars/{id}/update` 设置）。
"""
import base64
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlmodel import Session

from core.logger import logger
from core.security import get_current_user
from db.session import get_session
from models.car.car import Cars
from models.user.users import Users
from apis.api_docs import CAR_PANEL

car_panel_api = APIRouter(prefix='/cars')

PANEL_TIMEOUT = 30.0
# 只允许这些方法透传（面板本身只有 GET / POST）
PANEL_METHODS = ["GET", "POST", "PUT", "DELETE", "PATCH"]
# 透传的请求头（Host/Cookie 等一律不转）
FORWARD_HEADERS = ("content-type", "accept", "accept-language")
# 高频接口不写业务日志，避免刷屏（遥控 20Hz）
QUIET_PATHS = ("/api/teleop/cmd", "/api/ros/status", "/api/status", "/api/teleop/status")


def _panel_base(car: Cars) -> str:
    """取出并校验面板地址（必须是 http/https 绝对地址）"""
    url = (car.panel_url or "").strip()
    if not url:
        raise HTTPException(status_code=400,
                            detail=f"车 {car.id} 未配置面板地址，请先 PUT /api/cars/{car.id}/update "
                                   f'{{"panel_url": "http://39.108.77.178:16004"}}')
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="panel_url 必须以 http:// 或 https:// 开头")
    return url.rstrip("/")


def _panel_headers(car: Cars) -> dict:
    """面板 Basic Auth（client.json 的 map_ui_password 设了才需要）"""
    raw = (car.panel_auth or "").strip()
    if not raw or ":" not in raw:
        return {}
    token = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    return {"Authorization": "Basic " + token}


def _safe_target(base: str, path: str) -> str:
    """拼出目标地址并校验仍在 panel_url 的 origin 下（防 SSRF / 路径穿越）"""
    target = urljoin(base + "/", path.lstrip("/"))
    base_netloc = urlparse(base).netloc
    target_url = urlparse(target)
    if target_url.netloc != base_netloc:
        raise HTTPException(status_code=400, detail="非法的面板路径")
    if target_url.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="非法的面板路径")
    return target


def _rewrite_html(text: str, car_id: int) -> str:
    """把面板页面里的 /api/... 改写成 /api/cars/{id}/panel/api/...

    面板是我们自己写的单文件页面，接口都是 api('/api/xxx') 形式，
    这样 iframe 嵌进来以后，内部请求会走代理而不是打到后端根路径（404）。
    """
    prefix = f"/api/cars/{car_id}/panel"
    for quote in ("'", '"'):
        text = text.replace(f"{quote}/api/", f"{quote}{prefix}/api/")
    return text


@car_panel_api.api_route("/{car_id}/panel", methods=PANEL_METHODS, include_in_schema=False)
@car_panel_api.api_route("/{car_id}/panel/{path:path}", methods=PANEL_METHODS,
                         description=CAR_PANEL, summary="车端面板代理（转发到 panel_url）")
async def proxy_car_panel(
    car_id: int,
    request: Request,
    path: str = "",
    session: Session = Depends(get_session),
    user: Users = Depends(get_current_user),
):
    """把请求转发到车端面板（`GET /api/cars/{id}/panel/` 直接返回面板页面，可 iframe 嵌入）。

    常用转发目标：

    | 面板接口 | 作用 |
    |---|---|
    | `GET  /api/cars/{id}/panel/` | 面板页面（HTML） |
    | `GET  /api/cars/{id}/panel/api/teleop/status` | 链路状态 / 前方障碍 / 机身高度 |
    | `POST /api/cars/{id}/panel/api/teleop/ready` | 一键就绪（切手动源 + 启用遥控） |
    | `POST /api/cars/{id}/panel/api/teleop/cmd` | 速度指令（vx/vy/wz 归一化 -1~1，建议 10~20Hz） |
    | `POST /api/cars/{id}/panel/api/teleop/speed` | 速度倍率 `{"scale": 1.0}` |
    | `POST /api/cars/{id}/panel/api/teleop/stop` | 停止 |
    | `POST /api/cars/{id}/panel/api/ros/service` | 调用白名单 ROS 服务（stand/enable 等，需 confirm） |

    ⚠️ 遥控是高频操作，前端需要**定时**调 `/api/teleop/cmd`（后端 0.6s 收不到就自动归零）。
    """
    car = session.get(Cars, car_id)
    if not car:
        raise HTTPException(status_code=400, detail="小车不存在")

    base = _panel_base(car)
    target = _safe_target(base, path)

    headers = _panel_headers(car)
    for name in FORWARD_HEADERS:
        value = request.headers.get(name)
        if value:
            headers[name] = value

    body = b""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        body = await request.body()

    quiet = any(p in target for p in QUIET_PATHS)
    if not quiet:
        logger.info("面板代理 car=%s %s %s (操作人=%s)", car_id, request.method, path or "/", user.name)

    try:
        async with httpx.AsyncClient(timeout=PANEL_TIMEOUT, follow_redirects=True) as client:
            upstream = await client.request(
                request.method, target,
                params=dict(request.query_params),
                content=body or None,
                headers=headers,
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail=f"车端面板响应超时（{PANEL_TIMEOUT}s）：{base}")
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502,
                            detail=f"无法连接车端面板：{exc}（检查 {base} 是否可达 / frp 隧道是否正常）")

    content_type = upstream.headers.get("content-type", "application/octet-stream")
    payload = upstream.content
    if "text/html" in content_type:
        try:
            payload = _rewrite_html(payload.decode("utf-8"), car_id).encode("utf-8")
        except UnicodeDecodeError:
            pass   # 非 UTF-8 就原样返回

    return Response(content=payload, status_code=upstream.status_code, media_type=content_type)
