# 地图系统说明（后端 / 前端对接用）

> 适用版本：`agv_back_fastapi`（FastAPI + SQLModel）
> 最后更新：2026-11-25

## 1. 概念

一张「地图」= 一条 `maps` 记录 + 最多两个文件槽位：

| 槽位 | 字段前缀 | 用途 | 支持的格式 |
|---|---|---|---|
| 点云 | `pointcloud_file_*` | 三维点云（建图产物） | `.pcd` `.ply` `.las` `.laz` `.xyz` `.zip` |
| 栅格 | `grid_file_*` | 二维俯视底图（前端贴图） | `.png` `.jpg` `.jpeg` `.webp` `.bmp` `.gif` `.tif` `.tiff` |

`map_type` 只有两种：

- `tianditu`：天地图，只用「左上/右下」两个经纬度角点圈定区域，不需要文件；
- `local`：本地地图，「点云 + 栅格」绑在一条记录里，可只传一个，之后补传。

> 栅格文件对后端只是一个**静态文件**：不解析像素、不含 EPSG/GeoTIFF 地理参考。
> 地理配准完全靠 `bounds`（左上/右下两个经纬度）——详见第 5 节。

## 2. 返回字段

`GET /admin/maps/{map_id}`：

```json
{
  "code": 200,
  "msg": "Success",
  "data": {
    "id": 1,
    "name": "轮椅场地",
    "description": "一楼大厅",
    "map_type": "local",
    "center_lon": 113.972,
    "center_lat": 22.602,
    "zoom": 18,
    "lon_min": 113.9680,
    "lat_min": 22.5980,
    "lon_max": 113.9760,
    "lat_max": 22.6060,
    "pointcloud_file_url": "/static/maps/map_1_pc_scans.pcd",
    "pointcloud_file_type": "pcd",
    "pointcloud_file_size": 45678901,
    "pointcloud_file_upload_time": "2026-11-24T20:10:00",
    "grid_file_url": "/static/maps/map_1_grid_floor.png",
    "grid_file_type": "png",
    "grid_file_size": 245311,
    "grid_file_upload_time": "2026-11-24T20:12:00",
    "file_url": "/static/maps/map_1_pc_scans.pcd",
    "fallback_map_id": null,
    "bounds": {
      "left_top":     { "lon": 113.9680, "lat": 22.6060 },
      "right_bottom": { "lon": 113.9760, "lat": 22.5980 }
    },
    "car_ids": [3, 4],
    "car_count": 2,
    "user_ids": [2],
    "user_count": 1,
    "path_count": 3,
    "created_at": "2026-11-24T20:00:00"
  }
}
```

| 字段 | 说明 |
|---|---|
| `map_type` | `tianditu` 天地图 / `local` 本地地图 |
| `lon_min/lat_min/lon_max/lat_max` | 区域矩形：西 / 南 / 东 / 北 |
| `bounds` | 上面四个值的封装；四个值齐全时才返回，否则为 `null` |
| `pointcloud_file_url` / `grid_file_url` | **相对路径**，需拼服务地址：`http://<host>:8001 + <url>` |
| `file_url` | **兼容字段**：有点云时返回点云地址，否则返回栅格。**取栅格请用 `grid_file_url`** |
| `fallback_map_id` | 兜底地图（必须 `local`），天地图定位漂移时切到它 |
| `car_ids` / `user_ids` / `path_count` | 关联车辆、账户、路线数量（列表与详情才有） |

## 3. 接口清单

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/admin/maps/` | 地图列表（可按 `map_type` 过滤，按可见范围裁剪） | 登录用户 |
| GET | `/admin/maps/{id}` | 地图详情 | 登录用户（不可见返回 400） |
| POST | `/admin/maps/` | 新建地图 | 管理员 |
| PUT | `/admin/maps/{id}` | 修改（只传要改的字段） | 管理员 |
| POST | `/admin/maps/upload` | 上传点云 / 栅格文件 | 管理员 |
| POST | `/admin/maps/import-package` | 导入车端地图包（PCD+PGM+YAML 一次传，坐标系不变，见 §24） | 管理员 |
| POST | `/admin/maps/{id}/preview/regenerate` | 重新生成前端预览点云（不重传，见 §24.6） | 管理员 |
| DELETE | `/admin/maps/{id}/files/{kind}` | 删除某一类文件（`pointcloud` / `grid`） | 管理员 |
| DELETE | `/admin/maps/{id}` | 删除地图（有站点/路径点/普通路线时拒绝） | 管理员 |
| GET | `/admin/maps/{id}/cars` | 地图上的车 | 登录用户 |
| GET | `/admin/maps/{id}/paths` | 地图上的路线 | 登录用户 |
| GET | `/admin/maps/{id}/users` | 地图关联账户 | 管理员 |
| GET | `/api/cars/{car_id}/maps` | 某台车绑定地图（含文件地址与 bounds） | 登录用户 |

静态文件：`GET /static/maps/{filename}`（`/static` 由 StaticFiles 挂载，CORS 走全局中间件）。

> 注意：地图相关接口**没有 `/api` 前缀**（是 `/admin/maps/...`）；只有 `/api/cars/...`、`/api/oauth/...`、`/api/user/...`、`/api/profile` 带 `/api`。

## 4. 上传契约

```http
POST /admin/maps/upload
Content-Type: multipart/form-data

map_id=1
kind=grid                       # grid | pointcloud
file=@floor.png                 # 见下方白名单
```

- `kind=grid` → 栅格槽位，允许 `.png .jpg .jpeg .webp .bmp .gif .tif .tiff`
- `kind=pointcloud` → 点云槽位，允许 `.pcd .ply .las .laz .xyz .zip`
- 保存为 `static/maps/map_{id}_{pc|grid}_{安全文件名}**，同类型重复上传会删掉旧文件
- 空文件（0 字节）直接拒绝；大小无硬限制（建议栅格 ≤ 5 MB、点云 ≤ 200 MB）
- 返回：

```json
{
  "code": 200,
  "msg": "栅格文件上传成功",
  "data": {
    "map_id": 1,
    "kind": "grid",
    "file_type": "png",
    "content_type": "image/png",
    "file_size": 245311,
    "file_url": "/static/maps/map_1_grid_floor.png"
  }
}
```

## 5. 栅格格式约定（重点）

### 5.1 地理配准

| 图片位置 | 对应经纬度 |
|---|---|
| 上边缘 | `lat_max`（`bounds.left_top.lat`） |
| 下边缘 | `lat_min`（`bounds.right_bottom.lat`） |
| 左边缘 | `lon_min`（`bounds.left_top.lon`） |
| 右边缘 | `lon_max`（`bounds.right_bottom.lon`） |

- **无旋转、无倾斜、无投影**：像素在经纬度矩形内均匀分布；
- 每像素：`Δlon = (lon_max - lon_min) / img.width`，`Δlat = (lat_max - lat_min) / img.height`；
- 经纬度 → 图上像素：`px = (lon - lon_min) / Δlon`，`py = (lat_max - lat) / Δlat`。

### 5.2 Leaflet 贴图

```js
const bounds = [[d.lat_min, d.lon_min], [d.lat_max, d.lon_max]]  // [西南, 东北]
L.imageOverlay(API_BASE + d.grid_file_url, bounds, {
  opacity: 0.85,
  interactive: false,
}).addTo(map)
map.fitBounds(bounds)

// 画车/站点/路线：经纬度 → 画布像素
const toPx = (lon, lat, img) => [
  (lon - d.lon_min) / (d.lon_max - d.lon_min) * img.naturalWidth,
  (d.lat_max - lat) / (d.lat_max - d.lat_min) * img.naturalHeight,
]
```

天地图 / 高德 WebGL、原生 canvas 同理：把图片铺满 `bounds` 矩形，再用上式换算。

### 5.3 格式与内容建议

| 项 | 建议 |
|---|---|
| 容器 | **PNG（24/32 位）** 优先；`.tif` 需 geotiff.js，浏览器不原生支持 |
| 尺寸 | 边长 ≤ 4096 px |
| 朝向 | 正北朝上（上 = 北） |
| 像素含义（可选约定） | 浅色 = 可通行 / 黑 = 障碍 / 透明 = 未知 |
| 比例尺 | 建议 0.05 m/px，100 m × 100 m ≈ 2000 × 2000 px |

> 后端目前不做栅格规划，颜色约定只为将来接入占用栅格留口子。

### 5.4 翻转（flip_x / flip_y）与坐标一致性

前端反馈「图和点云上下/左右反了」时，可以给栅格加镜像：

| 参数 | 含义 | 翻转后 |
|---|---|---|
| `flip_x` | 左右镜像 | 图像第 0 列 = `max_x`（东） |
| `flip_y` | 上下镜像 | 图像第 0 行 = `min_y`（南） |

镜像不是「只翻图片」：后端会同时把 `grid_origin_x / grid_origin_y` 换成**新图左上角**的点云坐标，
并把 `px` / `py` 的符号并入仿射矩阵，因此 `/coords`、`/paths/{id}/points` 的换算**自动保持一致**，前端不用改代码。

| 组合 | 图像第 0 行 / 第 0 列 | `grid_origin_x` | `grid_origin_y` |
|---|---|---|---|
| 不翻 | 北 / 西 | `min_x` | `max_y` |
| `flip_y` | 南 / 西 | `min_x` | `min_y` |
| `flip_x` | 北 / 东 | `max_x` | `max_y` |
| 两者 | 南 / 东 | `max_x` | `min_y` |

在哪翻：`POST /admin/maps/upload-pointcloud`、`POST /admin/maps/{id}/pointcloud/process` 的 `flip_x/flip_y`；
或者**只重画栅格**（不动点云，1~2 秒）：`POST /admin/maps/{id}/grid/regenerate?flip_y=true`。

> 若同时设置了自定义 `tf_affine`，以矩阵为准（矩阵里已含翻转）；`grid_flip_*` 只影响「三轴 / 回退」模式。
> ROS 导出（§21）会**忽略**翻转，始终按规范方向生成 PGM。


## 6. 点云

- 支持 `.pcd .ply .las .laz .xyz .zip`；后端只存储，不解析；
- FAST-LIO 的 `scans.pcd` 常有数百 MB → 建议先体素降采样（5 cm）再传；
- 前端展示用 three.js / potree；坐标是建图时的局部坐标系，与经纬度**无对应关系**，如需对齐需自行算变换；
- 路线/站点不依赖点云，只依赖 `bounds`。

## 7. 权限与可见性

- 读：任何登录用户，但只能看到「自己负责的地图」（`admin` 不受限）；没有任何可见地图时列表返回空数组；
- 写：仅 `admin` 角色；
- 车-地图、用户-地图都是多对多：`PUT /api/cars/{id}/maps`、`PUT /api/user/{id}`（`map_ids`）为覆盖式设置，传 `[]` 解除全部。

## 8. FAQ

**Q：`file_url` 拿到的是 pcd，怎么取图片？**
用 `grid_file_url`；`file_url` 是历史兼容字段（优先点云）。

**Q：图片贴上去位置偏了？**
检查两点：① 图片上边缘是否为正北；② `bounds` 是否取的图片**四个角**（而非场地边界）。当前模型不支持旋转，斜拍/斜切的图无法精确对齐。

**Q：能传 zip 当栅格吗？**
不能。栅格必须是浏览器可直接渲染的图片；zip 仅用于点云。

**Q：为什么 `/static/maps/x.tif` 打不开？**
浏览器不原生支持 TIFF，服务器会按 `image/tiff` 返回，需要前端用 geotiff.js 解码。**建议转 PNG。**

**Q：地图删了文件还在吗？**
`DELETE /admin/maps/{id}` 会同时删除磁盘上的点云/栅格文件；只删单个文件用 `/files/{kind}`。

**Q：上传同名文件会怎样？**
按「同槽位覆盖」处理：先删旧文件再写新文件，文件名带 `map_{id}_{pc|grid}_` 前缀，不会影响另一类文件。

## 9. curl 示例

```bash
# 1) 登录拿 token
TOKEN=$(curl -s -X POST http://127.0.0.1:8001/api/oauth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"123456"}' | jq -r .data.token)

# 2) 新建 local 地图（左上/右下角点）
curl -s -X POST http://127.0.0.1:8001/admin/maps/ \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"轮椅场地","map_type":"local",
       "center_lon":113.972,"center_lat":22.602,"zoom":18,
       "left_top_lon":113.968,"left_top_lat":22.606,
       "right_bottom_lon":113.976,"right_bottom_lat":22.598}'

# 3) 上传栅格 / 点云
curl -s -X POST http://127.0.0.1:8001/admin/maps/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F map_id=1 -F kind=grid -F file=@floor.png

curl -s -X POST http://127.0.0.1:8001/admin/maps/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F map_id=1 -F kind=pointcloud -F file=@scans_down.pcd

# 4) 绑到轮椅（car_id=4）
curl -s -X PUT http://127.0.0.1:8001/api/cars/4/maps \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"map_ids":[1]}'

# 5) 前端取图
curl -s http://127.0.0.1:8001/admin/maps/1 \
  -H "Authorization: Bearer $TOKEN"
# → data.grid_file_url = /static/maps/map_1_grid_floor.png
# → 完整地址 = http://127.0.0.1:8001/static/maps/map_1_grid_floor.png
```
## 10. 点云处理（体素降采样 + 生成栅格）

```http
POST /admin/maps/{map_id}/pointcloud/process
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `leaf_size` | 0.05 | 体素降采样边长（米）；传 0 不降采样 |
| `grid_resolution` | 0.05 | 栅格分辨率（米/像素） |
| `grid_mode` | occupancy | `occupancy`=占用（黑白）/ `height`=高度灰度 |
| `z_low` / `z_high` | 0.15 / 1.8 | 障碍判定：相对地面（z 的 5% 分位）的高度区间（米） |
| `replace` | false | true=覆盖原点云；false=另存 `*_down.pcd` |
| `generate_grid` | true | 是否同时生成/覆盖栅格图 |

**实测**（114.8 MB / 9,569,412 点）：耗时 **2.1 s** → 354,019 点 / **4.05 MB**，栅格 **580×503 @0.05 m**（29 m × 25 m）。

说明：

- 只支持 `.pcd`（`DATA ascii` / `binary`）；`binary_compressed` 需先用 pcl / CloudCompare 转换；
- 处理后 `pointcloud_file_*` 指向降采样文件，**原文件保留在磁盘不删除**；
- 自动回填 `pointcloud_point_count`、`pc_min_x/max_x/min_y/max_y/min_z/max_z`、
  `grid_origin_x`、`grid_origin_y`、`grid_resolution`、`grid_width`、`grid_height`；
- 栅格图命名 `map_{id}_grid_auto_{res}m.png`，同槽位旧图会被删除。

返回：

```json
{ "code": 200, "msg": "点云处理完成",
  "data": {
    "before_points": 9569412, "after_points": 354019,
    "before_size": 114833120, "after_size": 4245893,
    "pointcloud_file_url": "/static/maps/map_1_pc_scans_20261125_0053_aligned_down.pcd",
    "bounds_of_cloud": {"min_x": -17.995, "max_x": 10.995, "min_y": -9.119, "max_y": 15.997, "min_z": -0.499, "max_z": 4.0},
    "grid": { "grid_file_url": "/static/maps/map_1_grid_auto_0_05m.png",
              "grid_width": 580, "grid_height": 503, "grid_resolution": 0.05,
              "grid_origin_x": -17.995, "grid_origin_y": 15.997, "z_floor": -0.01 },
    "elapsed_ms": 2103 } }
```

## 11. 坐标换算（栅格 ↔ 点云 ↔ 经纬度）

```http
GET /admin/maps/{map_id}/coords?px=290&py=251      # 栅格像素
GET /admin/maps/{map_id}/coords?x=0&y=0            # 点云米
GET /admin/maps/{map_id}/coords?lon=113.96874&lat=22.60414   # 经纬度
```

一次只传一组完整坐标，返回能算出来的全部值：

```json
{ "code": 200, "data": {
    "map_id": 1, "has_grid": true, "has_bounds": true, "input": "像素",
    "grid_resolution": 0.05, "grid_origin_x": -17.995, "grid_origin_y": 15.997,
    "grid_width": 580, "grid_height": 503,
    "px": 290.0, "py": 251.0, "x": -3.495, "y": 3.447,
    "lon": 113.96874, "lat": 22.60414 } }
```

换算公式：

```
x  = grid_origin_x + px * grid_resolution
y  = grid_origin_y - py * grid_resolution
px = (x - grid_origin_x) / grid_resolution
py = (grid_origin_y - y) / grid_resolution

lon = lon_min + (px / grid_width)  * (lon_max - lon_min)
lat = lat_max - (py / grid_height) * (lat_max - lat_min)
```

前提：

- 「像素 ↔ 点云」需要地图做过**点云处理**；
- 「经纬度 ↔ 像素」需要地图填了 **bounds**；
- 图像第 0 行 = **北**，第 0 列 = **西**（即栅格图必须正北朝上）。

## 12. 路线节点坐标（前端绘图 / 车端导航）

```http
GET /admin/paths/{path_id}/points?frame=lonlat   # 经纬度
GET /admin/paths/{path_id}/points?frame=grid     # 栅格像素 px/py
GET /admin/paths/{path_id}/points?frame=pc       # 点云米 x/y（车端用）

GET /api/cars/{car_id}/paths/{path_id}/points?frame=pc   # 车端专用（附带归属校验）
```

```json
{ "code": 200, "data": {
    "path_id": 1, "name": "P1", "frame": "pc",
    "map_id": 1, "map_type": "local",
    "has_grid": true, "has_bounds": true, "missing": 0,
    "points": [
      { "index": 0, "type": "site", "id": 1, "name": "S1", "stop_mode": "timed", "dwell_time": 20,
        "lon": 113.96865, "lat": 22.6042, "px": 100.0, "py": 37.5, "x": -12.816, "y": 10.281 },
      { "index": 1, "type": "waypoint", "id": 1, "name": "W1", "stop_mode": null, "dwell_time": null,
        "lon": 113.96885, "lat": 22.60408, "px": 510.0, "py": 270.0, "x": 7.505, "y": -1.681 }
    ],
    "car_id": 1, "car_map_ids": [1], "path_in_car_maps": true } }
```

- `missing` = 无法解析坐标的节点数量（&gt;0 说明节点没经纬度，或地图缺 bounds/grid）；
- `frame=pc` 时若地图缺 bounds，仍然返回 `x/y`，但 `lon/lat` 为 null。

## 13. 路线返回中的地图信息（map / loc / pc）

`GET /admin/paths/` 与 `GET /admin/paths/{id}` 现在额外返回：

```json
{
  "node_chain": [
    {"type": "site", "id": 1,
     "loc": {"lon": 113.96865, "lat": 22.6042},
     "pc": {"x": -12.816, "y": 10.281, "px": 100.0, "py": 37.5}}
  ],
  "map": {
    "id": 1, "name": "E2E-MAP", "map_type": "local",
    "center_lon": 113.96874, "center_lat": 22.60414, "zoom": 19,
    "bounds": {"left_top": {"lon": 113.9686, "lat": 22.60425},
               "right_bottom": {"lon": 113.96888, "lat": 22.60403}},
    "grid_file_url": "/static/maps/map_1_grid_auto_0_05m.png",
    "pointcloud_file_url": "/static/maps/map_1_pc_..._down.pcd",
    "grid_resolution": 0.05, "grid_origin_x": -17.995, "grid_origin_y": 15.997,
    "grid_width": 580, "grid_height": 503
  }
}
```

- `node_chain` 里**原本只有** `{type, id}`，`loc` / `pc` 是本次新增的回填字段；
- `loc` = 该节点（站点/路径点）的经纬度；`pc` = 换算到点云坐标系后的米制坐标（地图未处理点云时为 `null`）。

## 14. 统一响应结构 & 返回字段文档

所有接口返回：`{ "code": 200, "msg": "...", "data": ... }`。

以前 `/docs` 里看不到 `data` 的字段，是因为项目没有设置 `response_model`（FastAPI 无法推断 `data` 结构）。
现新增泛型响应壳 `schemas/resp.py::ApiResponse[T]`，以下接口已标注，Swagger 会完整展开返回字段：

| 接口 | response_model |
|---|---|
| `GET /admin/maps/` | `ApiResponse[List[MapOut]]` |
| `GET /admin/maps/{id}` | `ApiResponse[MapOut]` |
| `GET /admin/paths/` | `ApiResponse[List[PathOut]]` |
| `GET /admin/paths/{id}` | `ApiResponse[PathOut]` |
| `GET /admin/sites/` `GET /admin/sites/{id}` | `ApiResponse[List[SiteOut]]` / `ApiResponse[SiteOut]` |
| `GET /admin/waypoints/` `GET /admin/waypoints/{id}` | `ApiResponse[List[WaypointOut]]` / `ApiResponse[WaypointOut]` |

> 依赖：点云处理需要 **numpy**（已写入 `requirements.txt`），不需要 open3d / Pillow / PCL。
## 15. 地图变换（缩放 / 平移 / 旋转三轴）

栅格图与点云**不一定**正北朝上、也不一定与坐标轴对齐，所以用一组变换描述「像素 → 点云米」。

### 15.1 统一表示：2×3 仿射

```
x = a*px + b*py + c
y = d*px + e*py + f
```

参数来源按**优先级**取：

| 优先级 | 来源 | 说明 |
|---|---|---|
| 1 | `tf_affine` | JSON `[a,b,c,d,e,f]`，前端自己算好直接传（如三点对齐） |
| 2 | 三轴 `tf_scale`/`tf_rot_deg`/`tf_pitch_deg`/`tf_roll_deg`/`tf_tx`/`tf_ty` | 后端按欧拉角合成仿射 |
| 3 | `grid_resolution` / `grid_origin_x` / `grid_origin_y` | 点云处理生成的值（等价三轴全 0） |

> **为什么不是三个独立旋转？** 栅格是一张 2D 平面图。绕 X/Y 倾斜这张平面，在**正交俯视**下看到的是「压缩 + 剪切」，
> 数学上就是仿射矩阵；所以后端用仿射表达三轴效果，前端拖三个轴时后端负责换算。

### 15.2 三轴 → 仿射（后端实现，前端可照抄）

```
设 y=yaw(°), p=pitch(°), r=roll(°)，s=scale，T=(tx,ty)，c=cos、s_=sin：

a =  s*c(y)*c(p)
b = -s*(c(y)*s_(r)*s_(p) - s_(y)*c(r))
c =  tx
d =  s*s_(y)*c(p)
e = -s*(s_(y)*s_(r)*s_(p) + c(y)*c(r))
f =  ty
```

推导：图像点取 `(u, v, 0)`（`u = scale*px`，`v = -scale*py`，处理图像 y 向下），
按 `R = Rz(yaw) · Ry(pitch) · Rx(roll)` 旋转，正交俯视只取 X/Y 分量，再加平移。

- `pitch = roll = 0` 时退化为相似变换：`a = s·cos(y)`、`b = s·sin(y)`、`d = s·sin(y)`、`e = -s·cos(y)`；
- **只有 `scale` 是等比缩放**（和前端的感觉一致）；`pitch`/`roll` 用来把歪掉的图转正。

### 15.3 反变换（点云 → 像素）

```
det = a*e - b*d
px = ( e*(X-c) - b*(Y-f)) / det
py = (-d*(X-c) + a*(Y-f)) / det
```

### 15.4 接口

```http
GET /admin/maps/{map_id}/transform
PUT /admin/maps/{map_id}/transform
```

```json
// ① 简单（只有 yaw）
{ "scale": 0.05, "rot_deg": 3.5, "tx": -17.995, "ty": 15.997 }

// ② 三轴（前端拖三个轴）
{ "scale": 0.05, "rot_deg": 3.5, "pitch_deg": 10, "roll_deg": -4, "tx": -17.995, "ty": 15.997 }

// ③ 高级：前端自己算的仿射（优先级最高）
{ "affine": [0.0499, 0.0031, -17.995, 0.0031, -0.0499, 15.997] }

// ④ 重置：清空所有 tf_*，回退到点云处理生成的值
{ "reset": true }
```

- 传 ①/② 会**清掉旧的 `affine`**（三轴优先）；传 ③ 只写 `tf_affine`，不动三轴字段；
- 只改 `tf_*`，**不会改动 bounds**（bounds 决定图贴到天地图的位置）。

### 15.5 返回

```json
{ "code": 200, "data": {
    "map_id": 1,
    "has_grid": true, "has_bounds": true,
    "transform": {
      "mode": "euler",
      "affine": [0.04922, 0.00973, -17.995, 0.00973, -0.04922, 15.997],
      "scale": 0.05, "rot_deg": 3.5, "pitch_deg": 10, "roll_deg": -4,
      "tx": -17.995, "ty": 15.997, "source": "tf"
    },
    "grid_width": 580, "grid_height": 503,
    "image_size_m": { "width": 29.0, "height": 25.15 },
    "bounds_size_m": { "width": 28.8, "height": 24.4 },
    "scale_ratio": { "width": 1.0069, "height": 1.0307 },
    "corners_pc": {
      "lt": { "x": -17.995, "y": 15.997 }, "rt": { "x": 10.995, "y": 15.997 },
      "rb": { "x": 10.995, "y": -9.119 }, "lb": { "x": -17.995, "y": -9.119 } },
    "corners_lonlat": {
      "lt": { "lon": 113.9686, "lat": 22.60425 }, "rb": { "lon": 113.96888, "lat": 22.60403 } },
    "warnings": [] } }
```

- `mode`：`affine`（直接存矩阵）/ `euler`（三轴）/ `similarity`（只有 yaw）/ `grid`（回退到点云处理值）；
- `affine` 是**解析后的最终矩阵**，前端画图直接用这 6 个数即可；
- `scale_ratio` 偏离 1 超过 5% 时 `warnings` 会提示：图被拖动/旋转过，或 bounds 没跟着改。

### 15.6 前端三点对齐（可选）

已知三个像素点 `(px_i, py_i)` 与其在点云中的坐标 `(x_i, y_i)`，解 6 元一次方程组即可得到 `affine`：

```
[px1 py1 1] [a]   [x1]
[px2 py2 1] [b] = [x2]
[px3 py3 1] [c]   [x3]     同理解 d/e/f 用 y1..y3
```

解出后 `PUT /admin/maps/{id}/transform` 传 `{"affine": [...]}`。

## 16. 点云坐标点（站点 / 路径点 / node_chain）

前端在点云图上取点，**直接传点云米制坐标**即可，后端会自动换算经纬度并存两套。

### 16.1 站点 / 路径点

```http
POST /admin/sites/     { "name": "A站", "map_id": 1, "pc_x": -12.8, "pc_y": 10.3, "dwell_time": 20 }
POST /admin/waypoints/ { "name": "W1",  "map_id": 1, "pc_x": -5.2,  "pc_y": -3.1 }
```

| 你传的 | 后端做什么 |
|---|---|
| 只传 `pc_x` / `pc_y` | 用地图变换反算 `lon/lat`，**两套都存** |
| 只传 `lon` / `lat` | 正算 `pc_x` / `pc_y`，两套都存 |
| 两套都传 | 校验偏差，> 1 米返回 400 |
| 都不传 | 400（`lon/lat` 在库里是必填） |

> 只传 `pc_x/pc_y` 时要求地图已完成点云处理且填了 `bounds`，否则无法反算经纬度。

### 16.2 路线 node_chain

```json
[
  {"type": "site",     "id": 3},                  // 站点：有停靠语义（stop_mode / dwell_time）
  {"type": "point",    "x": 3.2, "y": -7.5},      // 纯几何点：点云米制坐标，不停靠
  {"type": "waypoint", "id": 1}
]
```

- `site` / `waypoint` 必须带 `id`；
- `point` 必须带 `x`、`y`（米），用于贝塞尔控制点等；
- 其它 `type` 一律 400。
## 17. 字段速查：每个接口「传什么」→「存什么 / 返回什么」

### 17.1 地图 `POST /admin/maps/`、`PUT /admin/maps/{id}`

| 请求字段 | 类型 | 必填 | 存到哪 / 作用 |
|---|---|---|---|
| `name` | str | 创建必填 | `maps.name` |
| `description` | str | 否 | `maps.description`（update 传 null 可清空） |
| `map_type` | str | 否（默认 tianditu） | `maps.map_type`：`tianditu` / `local` |
| `center_lon` / `center_lat` | float | 否 | `maps.center_lon/lat` 地图中心 |
| `zoom` | int | 否 | `maps.zoom` 默认缩放级别 |
| `left_top_lon` / `left_top_lat` | float | 否 | → `maps.lon_min` / `maps.lat_max` |
| `right_bottom_lon` / `right_bottom_lat` | float | 否 | → `maps.lon_max` / `maps.lat_min` |
| `lon_min` / `lat_min` / `lon_max` / `lat_max` | float | 否 | 直接写 `maps.*`（与上面角点二选一） |
| `fallback_map_id` | int | 否 | `maps.fallback_map_id`（兜底地图，必须 local） |

### 17.2 地图文件 `POST /admin/maps/upload`（multipart）

| 表单字段 | 说明 | 存到哪 |
|---|---|---|
| `map_id` | 地图ID | — |
| `kind` | `pointcloud` / `grid` | — |
| `file` | 点云 `.pcd`；栅格 `.png/.jpg/.jpeg/.webp/.bmp/.gif/.tif/.tiff` | 磁盘 `static/maps/map_{id}_{pc|grid}_<安全名>` + `pointcloud_file_*` / `grid_file_*` |

### 17.3 点云处理 `POST /admin/maps/{id}/pointcloud/process`（query）

| 参数 | 默认 | 作用 | 写回字段 |
|---|---|---|---|
| `leaf_size` | 0.05 | 体素边长（米），0=不降采样 | `pointcloud_file_path/size/type/upload_time`、`pointcloud_point_count` |
| `grid_resolution` | 0.05 | 米/像素 | `grid_resolution`、`grid_width`、`grid_height` |
| `grid_mode` | occupancy | occupancy / height | 生成 `grid_file_*` |
| `z_low` / `z_high` | 0.15 / 1.8 | 障碍判定高度区间 | 影响栅格内容 |
| `replace` | false | 覆盖原点云？ | true=写回原路径 |
| `flip_x` / `flip_y` | false | 栅格左右 / 上下镜像 | `grid_flip_x/y`、`grid_origin_x/y` |
| `generate_grid` | true | 是否生成栅格 | `grid_file_path` 等 |
| `keep_original` | false | **默认删除原始大点云**（只留降采样结果）；true=保留 | 磁盘 |
| — | — | 自动统计点云包围盒 | `pc_min_x/max_x/min_y/max_y/min_z/max_z`、`grid_origin_x/grid_origin_y` |

### 17.4 地图变换 `PUT /admin/maps/{id}/transform`

| 请求字段 | 存到哪 | 说明 |
|---|---|---|
| `scale` | `maps.tf_scale` | 米/像素，必须 > 0 |
| `rot_deg` | `maps.tf_rot_deg` | 旋转角（度，逆时针为正） |
| `tx` | `maps.tf_tx` | 图像原点对应的点云 X |
| `ty` | `maps.tf_ty` | 图像原点对应的点云 Y |
| `pitch_deg` | `maps.tf_pitch_deg` | 绕 X 轴倾角（度） |
| `roll_deg` | `maps.tf_roll_deg` | 绕 Y 轴倾角（度） |
| `affine` | `maps.tf_affine` | JSON `[a,b,c,d,e,f]`，优先级高于三轴 |
| `reset=true` | 清空上面 4 个 | 回退到点云处理生成的值 |

### 17.5 站点 `POST /admin/sites/`、`PUT /admin/sites/{id}`

| 请求字段 | 必填 | 存到哪 |
|---|---|---|
| `name` | 创建必填 | `sites.name` |
| `map_id` | 创建必填 | `sites.map_id` |
| `lon` / `lat` | 与 pc 二选一 | `sites.lon/lat`（另一套自动换算补全） |
| `pc_x` / `pc_y` | 与 lon/lat 二选一 | `sites.pc_x/pc_y`（点云米制坐标） |
| `dwell_time` | 否（默认 0） | `sites.dwell_time` 停靠秒数 |
| `stop_mode` | 否（默认 timed） | `sites.stop_mode`：`timed` / `wait_command` |
| `description` | 否 | `sites.description`（update 传 null 可清空） |

### 17.6 路径点 `POST /admin/waypoints/`、`PUT /admin/waypoints/{id}`

字段同站点，去掉 `dwell_time` / `stop_mode`：`name`、`map_id`、`lon/lat` 或 `pc_x/pc_y`、`description`。

### 17.7 路线 `POST /admin/paths/`、`PUT /admin/paths/{id}`

| 请求字段 | 必填 | 存到哪 |
|---|---|---|
| `name` | 创建必填 | `paths.name` |
| `path_type` | 创建必填 | `paths.path_type`（如 `折线` / `贝塞尔曲线` / `吸附道路`） |
| `node_chain` | 创建必填 | `paths.node_chain`（JSON 字符串） |
| `map_id` | 创建必填 | `paths.map_id`；同时**自动带入** `paths.map_type` |
| `car_id` | 否 | `paths.car_id` 专属车辆；update 传 null 解除 |
| `is_temp` | 否（默认 false） | `paths.is_temp` 临时路径（同车同图唯一，重复创建自动覆盖） |

`node_chain` 元素：

| 元素 | 含义 | 是否停靠 |
|---|---|---|
| `{"type":"site","id":3}` | 引用站点 | 是（`stop_mode` / `dwell_time`） |
| `{"type":"waypoint","id":1}` | 引用路径点 | 否 |
| `{"type":"point","x":3.2,"y":-7.5}` | 点云米制坐标裸点 | 否 |

### 17.8 路线坐标 `GET /admin/paths/{id}/points`、`GET /api/cars/{car_id}/paths/{path_id}/points`

| 查询参数 | 说明 |
|---|---|
| `frame=lonlat` | 返回 `lon/lat` |
| `frame=grid` | 返回 `px/py`（栅格像素） |
| `frame=pc` | 返回 `x/y`（点云米，**车端导航用**） |

每个点返回：`index`、`type`、`id`、`name`、`stop_mode`、`dwell_time`、`lon`、`lat`、`px`、`py`、`x`、`y`；`missing` 表示该坐标系下解析失败的节点数。

### 17.9 坐标换算 `GET /admin/maps/{id}/coords`

| 入参（三选一，必须成对） | 返回 |
|---|---|
| `px` + `py` | 全部：`px/py`、`x/y`、`lon/lat` |
| `x` + `y` | 全部 |
| `lon` + `lat` | 全部 |

算不出来的字段返回 `null`（例如地图没填 bounds 时没有 `lon/lat`）。

## 18. 这些说明在 /docs 里怎么看

本文档的章节**已经内嵌到 `/docs` 对应接口的 Description 里**（同一个 md 源，改这里重启即生效，不需要单独页面）：

| 想看什么 | 打开 `/docs` 里的哪个接口 | 对应章节 |
|---|---|---|
| 地图字段含义 | `GET /admin/maps/{id}` | §2 返回字段 + §5 栅格格式 |
| 上传点云/栅格 | `POST /admin/maps/upload` | §4 上传契约 |
| 一步建图 | `POST /admin/maps/upload-pointcloud` | §19 一步建图 |
| 点云滤波/生成栅格 | `POST /admin/maps/{id}/pointcloud/process` | §10 点云处理 |
| **地图变换（三轴 + 仿射）** | `GET` / `PUT /admin/maps/{id}/transform` | **§15** |
| 坐标换算 | `GET /admin/maps/{id}/coords` | §11 |
| 翻转 / 重画栅格 | `POST /admin/maps/{id}/grid/regenerate` | §5.4 + §22 |
| 导出 ROS 地图 | `GET /admin/maps/{id}/ros-map` | §21 |
| 路线节点类型 | `POST /admin/paths/` | §16 + §17.7 |
| 路线坐标（车端） | `GET /admin/paths/{id}/points` | §12 |
| 站点/路径点传点云坐标 | `POST /admin/sites/`、`/admin/waypoints/` | §16.1 + §17.5/17.6 |
| 车在点云图里的位置 | `POST /report/car_status` | §20 |

> 三轴在 Swagger 里看：`PUT /admin/maps/{id}/transform` → Schema 里的 `rot_deg`（三轴-1 / yaw）、
> `pitch_deg`（三轴-2）、`roll_deg`（三轴-3）；分别带示例值 3.5 / 10 / -4。

## 19. 一步建图（推荐）：上传点云直接生成地图

以前要「建空地图 → 上传 → 调 process」，还会把原始大 PCD 留在磁盘。现在有一步到位的接口：

```http
POST /admin/maps/upload-pointcloud      # multipart/form-data
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `file` | 必填 | 点云文件（`.pcd`，`DATA=ascii / binary`） |
| `name` | 必填 | 地图名称 |
| `map_id` | 空=自增 | **前端指定地图ID**；已存在返回 400 |
| `description` | 空 | 备注 |
| `map_type` | `local` | 地图类型 |
| `center_lon` / `center_lat` / `zoom` | 空 | 默认南科大基准 / 17 |
| `left_top_lon/lat`、`right_bottom_lon/lat` | 空 | 区域角点（可后补） |
| `leaf_size` | 0.05 | 体素降采样边长（米），0=不降采样 |
| `grid_resolution` | 0.05 | 栅格分辨率（米/像素） |
| `grid_mode` | `occupancy` | `occupancy` / `height` |
| `z_low` / `z_high` | 0.15 / 1.8 | 障碍判定高度区间（米） |
| `flip_x` / `flip_y` | false / false | 栅格左右 / 上下镜像（见 §5.4）；翻转后 origin 自动换到新左上角 |
| `keep_original` | **false** | 是否保留原始大点云；默认只留降采样结果 |

内部流程（一次请求内完成，任一步失败自动回滚并删除半成品）：

```
上传流 -> 临时文件 -> 体素降采样 -> map_{id}_pc_<名>_down.pcd
       -> 俯视投影 -> map_{id}_grid_auto_<res>m.png
       -> 回填 pc_min/max、pointcloud_point_count、grid_origin/res/width/height
       -> 删除临时文件（keep_original=false 时原图完全不落盘）
```

返回（地图完整信息 + 处理统计）：

```json
{ "code": 200, "msg": "地图创建成功",
  "data": {
    "id": 7, "name": "轮椅场地", "map_type": "local",
    "pointcloud_file_url": "/static/maps/map_7_pc_scans_aligned_down.pcd",
    "grid_file_url": "/static/maps/map_7_grid_auto_0_05m.png",
    "pointcloud_point_count": 354019,
    "pc_min_x": -17.995, "pc_max_x": 10.995, "pc_min_y": -9.119, "pc_max_y": 15.997,
    "grid_origin_x": -17.995, "grid_origin_y": 15.997,
    "grid_resolution": 0.05, "grid_width": 580, "grid_height": 503,
    "bounds": null,
    "stats": { "before_points": 9569412, "after_points": 354019,
               "before_size": 114833120, "after_size": 4245893,
               "elapsed_ms": 2841, "original_kept": false } } }
```

与旧流程对比：

| | 旧流程（建壳 → upload → process） | 一步建图 |
|---|---|---|
| 请求次数 | 3 次 | **1 次** |
| map_id | 只能自增 | 可指定 |
| 原始大 PCD | 默认保留 | **默认删除** |
| 失败清理 | 需手动删 | 自动回滚删行删文件 |

> `POST /admin/maps/{id}/pointcloud/process` 仍然保留，用于「对已有地图的点云再次滤波 / 重新生成栅格」，
> 它也新增了 `keep_original` 参数，默认 false。


## 20. 车辆在局部点云图中的位置

前端要在点云/栅格图上画车，需要车在**点云坐标系**下的位姿（不是经纬度）。

### 20.1 数据流

```
车端定位（ROS 里的 map 坐标系位姿）
      ↓ POST /report/car_status   （pc_map_id / pc_x / pc_y / pc_yaw）
      ↓ 入库 cars.pc_map_id / pc_x / pc_y / pc_yaw
      ├─→ WebSocket `map` 频道广播（实时推给前端地图页）
      └─→ GET /api/cars/list 返回
```

### 20.2 上报方式（三种，按可信度）

| 车端传的 | 后端行为 |
|---|---|
| `pc_x` + `pc_y`（可带 `pc_yaw`、`pc_map_id`） | **直接采用**，最可信 |
| 只传 `lon`/`lat`/`yaw` | 用地图的 `bounds` + `transform` **自动换算** `pc_x/pc_y/pc_yaw`（需要地图做过点云处理且填了 bounds） |
| 都不传 / 换算失败 | **保持上一次的值**，不会把已有位姿清空 |

`pc_map_id` 不传时：若车辆只绑定了一张地图，自动用那张；绑定多张时必须明确传。

### 20.3 字段与坐标约定

| 字段 | 含义 |
|---|---|
| `pc_map_id` | 位姿所属地图（点云坐标系） |
| `pc_x` / `pc_y` | 点云坐标（米） |
| `pc_yaw` | 点云坐标系航向角（**度**，`+x` 轴为 0，逆时针为正） |
| `lon` / `lat` / `yaw` | 仍照常上报（`yaw` 是 0=正北、顺时针） |

> 航向换算：后端会在地图上沿航向前进 1 米取第二点，两点都换算到点云后取 `atan2`，因此自动包含地图旋转。

### 20.4 前端画车

```js
// 方式一：用 /coords 把点云坐标换成像素
const { px, py } = (await api.get(`/admin/maps/${car.pc_map_id}/coords?x=${car.pc_x}&y=${car.pc_y}`)).data

// 方式二：自己用 transform 的仿射矩阵算（省一次请求）
// px = ( e*(x-c) - b*(y-f)) / det ，py = (-d*(x-c) + a*(y-f)) / det
// 朝向：画箭头时用 pc_yaw（相对 +x 轴逆时针）
```

`GET /api/cars/list` 与 WS 广播里的车辆对象都会带：

```json
{ "car_id": 4, "lon": 113.96878, "lat": 22.60420, "yaw": 90,
  "pc_map_id": 1, "pc_x": 0.05, "pc_y": -0.05, "pc_yaw": 0.0,
  "speed": 0.5, "battery": 80 }
```
### 20.5 完整 6DoF 位姿（v2）

车端还可以上报完整位姿，字段全部可选：

| 字段 | 单位 | 说明 |
|---|---|---|
| `pc_x` / `pc_y` / `pc_z` | 米 | 点云坐标；`pc_z` 相对点云原点（**不是海拔**） |
| `pc_roll` / `pc_pitch` / `pc_yaw` | 度 | 欧拉角，右手系；`pc_yaw` 为 `+x` 轴 0、逆时针为正 |

规则：

- **逐字段合并**：本次没传的字段保持上一次的值，不会被清零；
- `pc_roll/pc_pitch/pc_yaw` 超出 `(-180, 180]` 会自动归一（190 → -170）；
- `pc_z` 超出 `[-1000, 1000]` 米返回 400；
- 只报 `lon/lat/yaw` 时，只能换算 `pc_x/pc_y/pc_yaw`，`pc_z` 与 `roll/pitch` **保持原值**（2D 经纬度算不出姿态）。

用途对照：

| 用途 | 需要的字段 |
|---|---|
| 栅格/点云俯视图上画车 + 朝向箭头 | `pc_x` `pc_y` `pc_yaw` |
| 3D 点云里摆车模（含坡度、姿态） | `pc_x/y/z` + `pc_roll/pitch/yaw` |
| 车端导航（下发路径） | 只需 `pc_x` `pc_y` |


## 21. 导出 ROS 地图（map_server / AMCL 用）

```http
GET /admin/maps/{map_id}/ros-map
```

| 查询参数 | 默认 | 说明 |
|---|---|---|
| `occupied_thresh` | 0.65 | 写进 yaml 的占用概率阈值 |
| `free_thresh` | 0.196 | 写进 yaml 的空闲概率阈值 |
| `negate` | 0 | 0=黑=占用（默认）/ 1=反色 |
| `z_low` / `z_high` | 0.15 / 1.8 | 障碍判定高度区间（米，相对地面） |

做了什么：

1. 用地图里**降采样后的点云**，按地图当前栅格帧（`grid_origin_x/y` + `grid_resolution` + `grid_width/height`）重新投影；
2. 输出 ROS 语义的灰度值：**0=占用、254=空闲、205=未知**，写成 `P5` 二进制 PGM；
3. `yaml.origin` 取图像**左下角**像素在点云坐标系中的位置，`yaw` 取变换的旋转角，`resolution` 取米/像素；
4. 两个文件写到 `static/maps/map_{id}_ros.pgm` 与 `.yaml`，可直接下载到车端。

返回示例：

```json
{ "code": 200, "msg": "ROS 地图导出成功",
  "data": {
    "map_id": 1,
    "pgm_url": "/static/maps/map_1_ros.pgm",
    "yaml_url": "/static/maps/map_1_ros.yaml",
    "yaml": "image: map_1_ros.pgm\nresolution: 0.1\norigin: [-10.000000, -8.100000, 0.000000]\nnegate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n",
    "resolution": 0.1,
    "width": 201, "height": 161,
    "origin": [-10.0, -8.1, 0.0],
    "origin_yaw_deg": 0.0,
    "cells": { "occupied": 718, "free": 31641, "unknown": 2 },
    "usage": "下载 pgm+yaml 到车端同一目录，然后 rosrun map_server map_server <目录>/map_1_ros.yaml"
  } }
```

### 21.1 车端怎么用

```bash
# 1) 把两个文件放到同一目录（yaml 里的 image 是相对路径）
scp map_1_ros.pgm map_1_ros.yaml xxz@<车端>:/home/xxz/maps/

# 2) 起 map_server（ROS1 noetic）
rosrun map_server map_server /home/xxz/maps/map_1_ros.yaml
#    或写进 launch：
#    <node pkg="map_server" type="map_server" name="map_server"
#          args="/home/xxz/maps/map_1_ros.yaml" />

# 3) AMCL + move_base 里把 global_costmap 的 static_map 指向这个 map
#    AMCL 初始位姿用 /initialpose 设置（x/y 直接用点云坐标）
rosrun amcl amcl scan:=/scan
rostopic pub /initialpose geometry_msgs/PoseWithCovarianceStamped \
  '{header: {frame_id: "map"}, pose: {pose: {position: {x: 0.0, y: 0.0}, orientation: {w: 1.0}}}}'
```

### 21.2 已知限制

- **只支持「等比 + 旋转」的相似变换**：`map_server` 的 `origin` 只有 (x, y, yaw)，吃不下剪切/非等比。
  地图变换里如果设了 `pitch_deg` / `roll_deg`（或自己传了带剪切的 `affine`），本接口会返回 400，
  提示先把它们置 0（置 0 后等价的旋转仍可用 `rot_deg` 表达）。
- `origin` 用的是**像素位置**（不是格中心），与点云坐标差半个像素（0.05 m 分辨率下 2.5 cm），可忽略。
- 占用/空闲判定是**俯视高度带**启发式（默认地面以上 0.15~1.8 m 有点即占用），不是概率栅格；
  玻璃、悬空物、坡道等会有误差，可按需调 `z_low/z_high` 重新导出。
- 地图是 2D 的：车辆必须有 `scan`（或可降维的点云）与 `odom`，才能用 AMCL 定位。
- 导出**忽略 `flip_x / flip_y`**：PGM 始终按「图像上方 = +y」的规范方向生成，
  `yaml.origin` 取左下角（`pc_min_x, pc_min_y`）；响应里 `ros_export_ignores_flip=true` 表示该地图开过镜像。


## 22. 栅格图「方向不对」自测方法（给前端）

后端已用合成点云验证：**生成的栅格是「图像上方 = 点云 +y」**，并且 `coords` 与图片自洽。
若看起来反了，按下面顺序定位，别急着改图。

### 步骤 1：先分清是「镜像」还是「旋转」

- 只是上下颠倒、左右正常 → **镜像**（`flip_y`）或渲染 y 轴方向问题；
- 上下左右**都**颠倒（等于转了 180°）→ 是**旋转**，用 `PUT /transform {"rot_deg": 180}`，**不要用 flip**（flip 会把场地左右弄反）。

### 步骤 2：三个对照实验

| 实验 | 做法 | 说明 |
|---|---|---|
| ① 直接看 PNG | 浏览器打开 `grid_file_url` | 这就是后端视角；后端不会再翻一次 |
| ② 与点云对照 | 找场地里**只在一边**的物体（门、柱子、充电桩），看它在 PNG 的上面还是下面 | 与点云里该物体在 +y / -y 是否一致 |
| ③ 与天地图对照 | 用 `bounds` 叠图后，看同一物体在实景的哪一侧 | 分别验证「南北」与「东西」 |

### 步骤 3：按结论处理

| 现象 | 处理 |
|---|---|
| ②错（点云里在 +y，图里却在下方） | 前端渲染坐标系问题（three.js 默认 y-up、canvas y 向下）→ `flip_y=true`，或修渲染 |
| ②对、③错且整体转了 180° | 点云 +y 指向南 → `PUT /transform {"rot_deg": 180}` |
| ②对、③错且左右颠倒 | 检查 `bounds`：`left_top` 必须是「西 + 北」，`right_bottom` 是「东 + 南」 |
| ②③都对但和记忆中的场地不符 | 建图时朝向问题，重新建图或整体旋转 |

### 步骤 4：翻转后自检

```http
POST /admin/maps/{id}/grid/regenerate?flip_y=true     # 只重画栅格，不动点云
GET  /admin/maps/{id}/transform                       # flip_y 应为 true，corners_pc 随之变化
GET  /admin/maps/{id}/coords?px=0&py=0                # flip_y 后应变成 (min_x, min_y)
```

- `scale_ratio` 偏离 1 超过 5% 时 `warnings` 会提示：说明 `bounds` 与实际尺寸对不上（图被拖过或没填对）；
- 翻转不会影响车端：车端用的是 `points?frame=pc`（点云米制），与图像方向无关。


## 23. 车端同步清单与客户端

### 23.1 `GET /api/cars/{car_id}/manifest`

车端启动/定时调用一次，就能知道「要下哪些地图文件」和「有哪些路线」：

```json
{
  "car": { "car_id": 4, "name": "轮椅", "control_mode": "AUTO", "status": 1,
           "pc_map_id": 1, "pc_x": 1.5, "pc_y": -2.5, "pc_z": 0.35,
           "pc_roll": 2.0, "pc_pitch": -1.5, "pc_yaw": 45.0 },
  "maps": [{
    "id": 1, "name": "轮椅场地", "map_type": "local",
    "center_lon": 113.96874, "center_lat": 22.60414, "zoom": 19,
    "bounds": { "left_top": {"lon": 113.9686, "lat": 22.6043},
                "right_bottom": {"lon": 113.96896, "lat": 22.6041} },
    "grid": { "url": "/static/maps/map_1_grid_auto_0_1m.png", "size": 983,
              "mtime": "2026-11-25T03:22:26", "width": 99, "height": 99,
              "resolution": 0.1, "flip_x": false, "flip_y": false,
              "grid_origin_x": -4.95, "grid_origin_y": 4.95 },
    "pointcloud": { "url": "/static/maps/map_1_pc_x_down.pcd", "size": 121212, "type": "pcd", "points": 10100 },
    "ros_map": { "yaml_url": "/static/maps/map_1_ros.yaml", "pgm_url": "/static/maps/map_1_ros.pgm" },
    "transform": { "mode": "grid", "affine": [0.1, 0, -4.95, 0, -0.1, 4.95], "scale": 0.1 }
  }],
  "paths": [
    { "id": 3, "name": "A-B", "path_type": "折线", "map_id": 1, "map_type": "local",
      "car_id": null, "is_temp": false, "node_count": 3 }
  ]
}
```

- 文件地址是**相对路径**，拼 `server + url` 即可下载（`/static/maps/*` 公开，不需要 token）；
- 用 `size + mtime` 判断是否需要重新下载；`node_count` 变化才需要重新拉 `points`；
- `ros_map` 只在导出过 ROS 地图（§21）后才出现。

### 23.2 车端客户端（单服务）

`agv_client/` 把原来的 `main.py` / `forwarder_node.py` / `command_listener.py` 合并成一个常驻服务：

```
agv_client/
  __main__.py    # python3 -m agv_client --config client.json
  config.py      # JSON 配置 + AGV_* 环境变量覆盖
  api.py         # 登录/token 刷新、上报、manifest、points、文件下载
  sync.py        # 地图文件缓存（size+mtime）
  reporter.py    # 0.5s 上报（含 6DoF 位姿）
  commands.py    # WS 指令通道（注册/回执/重连）
  runner.py      # start/stop/pause/resume/depart
  ros_bridge.py  # 可选 ROS：/amcl_pose 或 /odom → 发 nav_msgs/Path
  state.py       # 线程安全状态
```

```bash
cp client.json.example client.json    # 改 server / car_id / 密码 / video_streams
python3 -m agv_client --config client.json --once   # 自检：登录+清单+下载+上报一次
python3 -m agv_client --config client.json          # 常驻（systemd 托管）
```

- 没有 roscore 时自动降级为「只上报 + 只打印指令」；
- 执行 `start` 时才会 `GET /api/cars/{id}/paths/{pid}/points?frame=pc` 拉坐标；
- 导航栈消费 `ros_path_topic`（默认 `/agv/path`，`nav_msgs/Path`），停车发 `/agv/stop` + `/cmd_vel` 零速。

---

## 24. 车端地图包导入（`POST /admin/maps/import-package`）

### 24.1 为什么需要单独一个接口

车端建图会产出**两套坐标**：

| 文件 | 坐标系 | 说明 |
|---|---|---|
| `FAST_LIO/PCD/scans.pcd` | `camera_init` | FAST-LIO 原始点云，地面未找平，原点是建图起点 |
| `maps/<name>/<name>_cloud.pcd` | `map` | 做过 `camera_init→map` + **地面自动找平**，车端导航实际用它 |
| `maps/<name>/<name>.pgm/.yaml` | `map` | `map_server` 栅格，`yaml.origin` = 左下角 + `resolution` |

§19 的 `upload-pointcloud` 接收的是 `scans.pcd`（`camera_init` 系），后端自己降采样 + 投影生成栅格。
而车端导航用的是 `map` 系，两者差一个找平变换 ⇒ 前端画的路线交给车端会偏。

**所以要传车端实际使用的那一套产物**，本接口接收后**不做任何坐标变换**，只把
`yaml.origin / resolution` 如实写进地图记录。

### 24.2 请求（multipart/form-data）

| 字段 | 必填 | 说明 |
|---|---|---|
| `file_pcd` | 是 | `<name>_cloud.pcd`（`map` 系，0.10m 体素） |
| `file_grid` | 否 | `<name>.pgm`（ROS 语义：0=占用 / 254=空闲 / 205=未知），也接受 `.png` |
| `file_meta` | 否 | `<name>.yaml`（`resolution` / `origin` / `negate` / 阈值） |
| `name` | 是 | 地图名称（通常=车端包名） |
| `map_id` | 否 | 指定ID；不传自增，已存在返回 400 |
| `leaf_size` | 否 | 再降采样（米），默认 **0=原样**（已 0.10m 体素） |
| `grid_resolution` | 否 | 不传则用 yaml 的 `resolution`，再缺省 0.05 |
| `left_top_lon/lat`、`right_bottom_lon/lat` | 否 | 区域角点（前端叠加天地图用） |

处理逻辑：

1. PCD 读入（可选再降采样），回填 `pointcloud_point_count` / `pc_min_*` / `pc_max_*`；
2. `pgm` 按 yaml 阈值转成前端直观的 RGBA PNG：占用=深灰、空闲=白、未知=透明
   （**尺寸与像素布局不变**，所以 `grid_width/height` 与车端 PGM 完全一致）；
3. `origin`（图像左下角 + yaw）换算成后端「图像左上角」的 `grid_origin_x/y`：

   ```
   tx = origin_x - H * res * sin(yaw)      # grid_origin_x
   ty = origin_y + H * res * cos(yaw)      # grid_origin_y
   ```

   `yaw ≠ 0` 时写入 `tf_rot_deg`（后端三轴模型与 `map_server` 的相似变换同构，
   `像素 ↔ 点云` 换算误差为 0）；
4. 同时落一份 `map_{id}_ros.pgm/.yaml`，`manifest.ros_map` 直接可复用；
5. 任一步失败回滚：删掉地图记录与半成品文件。

### 24.3 返回里的关键字段

```json
{
  "id": 10, "name": "lab01",
  "grid_origin_x": -6.684617, "grid_origin_y": 105.504839,
  "grid_resolution": 0.05, "grid_width": 500, "grid_height": 2171,
  "stats": {
    "frame_source": "ros_yaml",          // ros_yaml=坐标系与车端一致；generated/image_bbox=可能偏
    "before_points": 452544, "after_points": 452544,
    "yaw_deg": 0.0,
    "ros_files": { "pgm_url": "/static/maps/map_10_ros.pgm", "yaml_url": "/static/maps/map_10_ros.yaml" },
    "warnings": []
  }
}
```

> `frame_source` 不是 `ros_yaml` 时，`warnings` 会提示原因（通常是没有传 `<name>.yaml`）。

### 24.4 车端一条命令搞定

```bash
# 上传（PCD + PGM + YAML 自动一起传）
python3 -m agv_client -c client.json --upload-map lab01 \
    --bounds 113.96860 22.60425 113.96888 22.60403

# 看本机有哪些包 / 与后端是否一致 / 把后端图拉回本机
python3 -m agv_client -c client.json --list-local-maps
python3 -m agv_client -c client.json --map-diff
python3 -m agv_client -c client.json --pull-map 10 --as lab01
# → maps/lab01/{lab01_cloud.pcd, lab01.pgm, lab01.yaml}
# → roslaunch go2_mid360_nav navigation.launch map_name:=lab01
```

### 24.5 与 §19 `upload-pointcloud` 怎么选

| 场景 | 用哪个 |
|---|---|
| 手上只有 `FAST_LIO/PCD/scans.pcd` | §19 `upload-pointcloud` |
| 车端已跑完 `stop_mapping.sh`，有 `maps/<name>/` | **本节 `import-package`**（坐标系与车端一致） |
| 想改栅格模式/翻转/重画 | `POST /admin/maps/{id}/grid/regenerate` |

### 24.6 预览点云（前端 3D 渲染用）

**问题**：车端 `<name>_cloud.pcd` 是 0.10m 体素，实测 `hall1` 有 **452,544 点 / 6.9MB**，
浏览器直接渲染会卡；而且点云里还混着**天花板（z 到 16m）**和**走廊/玻璃反射的远处离群点**
（xy 到 113×135m，但栅格只有 25×108m）。

**处理**：后端在地图记录里额外维护一份「预览点云」，生成规则固定三步：

```
1) 栅格范围裁剪   去掉地图外的离群点
2) 高度过滤       z ∈ [floor-0.3, floor+2.5]   （floor = z 的 5% 分位）
3) 体素降采样     默认 0.25m
```

**实测效果**（hall1）：

| 产物 | 点数 | 大小 | 用途 |
|---|---|---|---|
| `pointcloud_file_url` | 452,544 | 6.91 MB | 定位 / 导出 ROS 地图 / 重处理，**前端不要直接渲染** |
| **`preview_file_url`** | **32,021** | **0.38 MB** | **前端 3D 渲染** |
| `grid_file_url` | 108 万 px | 37 KB | 前端 2D 叠加 |

降幅：**点数 -93%，体积 -93%**。

#### 上传时生成

`POST /admin/maps/import-package`（以及 `upload-pointcloud` / `pointcloud/process`）新增 4 个参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `preview_leaf_size` | `0.25` | 预览体素（米）；**0 = 不生成** |
| `preview_z_low` | `-0.3` | 相对地面的高度下限 |
| `preview_z_high` | `2.5` | 相对地面的高度上限 |
| `preview_clip_to_grid` | `true` | 是否按栅格范围裁剪 |

返回 `data.preview_file_url` 与 `stats.preview`（含 `before_points / clip_points / band_points / after_points / floor_z / z_low / z_high / file_size`）。

#### 老地图补生成（不用重传）

```http
POST /admin/maps/{id}/preview/regenerate?leaf_size=0.25
```

- 用**已上传的原始点云**重新生成，`pointcloud_file_path` 与栅格都不动；
- 前端还嫌重就换粗：`leaf_size=0.35`（约 1.8 万点）/ `0.5`（约 0.8 万点）；
- `leaf_size=0` = 删除预览（字段清空、文件删除）。

#### 前端用法

```diff
- const pcd = await loadPCD(map.pointcloud_file_url);   // 45 万点，卡
+ const pcd = await loadPCD(map.preview_file_url || map.pointcloud_file_url);  // 3.2 万点
```

2D 场景继续用 `grid_file_url`；`pointcloud_file_url` 只在「下载原始点云/离线分析」时用。

### 24.7 地图输出里的 `origin`（点云原点 / 摄像机原点）

地图详情、列表（`GET /admin/maps/`、`/admin/maps/{id}`、`GET /api/maps/{id}/cars` 等）都会带：

```json
"origin": {
  "x": 0.0, "y": 0.0,
  "px": 133.69, "py": 2110.1,
  "lon": 113.96867487, "lat": 22.60403617
}
```

| 字段 | 含义 |
|---|---|
| `x` / `y` | 恒为 `0, 0` —— 点云坐标系原点就是**建图起点 = 摄像机原点** |
| `px` / `py` | 该原点落在栅格图上的像素位置（前端画十字/坐标轴直接用） |
| `lon` / `lat` | 按 bounds 铺满换算的经纬度（地图没填 bounds 时这两个键不存在） |

> 前端在 3D 场景里可以用它画一个「原点 gizmo」；2D 叠图时用 `px/py`。
> 车端面板「查看栅格」也会自动在这个位置画红十字符号。



---

## 25. 车辆 3D 模型（GLB）与缩放比例

前端为每辆车准备了一个 glb 模型，后端在 `cars` 表上保存「模型地址 + 显示参数」，前端在地图上按
`pc_x / pc_y / pc_yaw` 摆放模型即可。

### 25.1 为什么 `model_scale` 放在**车**上，而不是地图上

| 角度 | 说明 |
|---|---|
| 语义 | `model_scale` 表达「glb 模型单位 → 地图米制」的换算，**与具体地图无关** |
| 一致性 | 同一辆车在任何一张米制地图上，视觉大小都应当相同 |
| 数据模型 | 放地图会变成「N 张图 × M 辆车」的冗余，且"某车上某图的比例"无处安放 |
| 实际约束 | 一辆车只有一个 3D 模型、一个缩放；换地图不需要换比例 |

> 如果将来某张图的**坐标不是米制**（例如自定义缩放栅格），再给地图加一个「整体比例」字段，
> 前端用 `car.model_scale × map.pc_scale` 叠加即可 —— 但这不是当前需求。

### 25.2 车辆新增字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `model_url` | str | 模型地址：`/static/models/car_3_model.glb` 或外部 URL；`null`=未绑定 |
| `model_file_path` | str | 磁盘路径（上传后自动填） |
| `model_file_size` | int | 文件大小（字节） |
| `model_file_upload_time` | datetime | 上传时间 |
| `model_scale` | float | **缩放比例**（默认 `1.0` = 模型单位就是米） |
| `model_roll_offset` | float | 横滚偏移（度，绕 X 轴） |
| `model_pitch_offset` | float | 俯仰偏移（度，绕 Y 轴） |
| `model_yaw_offset` | float | 朝向偏移（度，绕 Z 轴） |

> 三个偏移都是「模型自身姿态」的安装误差校正，与 `pc_roll/pc_pitch/pc_yaw`（车端上报的实时姿态，ROS RPY）**相加**后使用。

`GET /api/cars/list`、`GET /api/maps/{id}/cars` 都会返回这些字段。

### 25.3 接口

**上传/替换模型**

```http
POST /api/cars/{car_id}/model
Content-Type: multipart/form-data

file=@dog.glb          # 支持 .glb / .gltf / .zip（gltf+贴图打包），≤50MB
```

返回：

```json
{
  "car_id": 3,
  "model_url": "/static/models/car_3_model.glb",
  "model_file_size": 204800,
  "model_file_type": "glb",
  "model_scale": 1.0,
  "model_yaw_offset": 0.0,
  "upload_time": "2026-12-02T22:47:00"
}
```

- 同名覆盖；换后缀（glb → gltf）会删除旧文件；
- 文件落在 `static/models/car_{id}_model.{ext}`，通过 `/static/models/...` 直接访问。

**删除模型**

```http
DELETE /api/cars/{car_id}/model      # 清空字段 + 删除文件
```

**调整缩放 / 朝向 / 直接指定外部 URL**

```http
PUT /api/cars/{car_id}/update
Content-Type: application/json

{ "model_scale": 0.8, "model_roll_offset": 0, "model_pitch_offset": 0, "model_yaw_offset": 90 }
```

- `model_scale` 必须 > 0，否则返回 400；
- 三个 offset 单位都是**度**，可正可负；
- `model_url` 也可以在这里直接传（清空传 `null`），适合「模型已挂在 CDN 上」的情况。

### 25.4 前端渲染建议（三轴）

```js
const DEG = Math.PI / 180;

const car = cars.find(c => c.car_id === id);
if (car.model_url) {
  loadGLB(car.model_url).then(model => {
    // 1) 车端 6DoF（ROS RPY，度） + 模型安装偏移（度）
    const roll  = ((car.pc_roll  ?? 0) + (car.model_roll_offset  ?? 0)) * DEG;
    const pitch = ((car.pc_pitch ?? 0) + (car.model_pitch_offset ?? 0)) * DEG;
    const yaw   = ((car.pc_yaw   ?? 0) + (car.model_yaw_offset   ?? 0)) * DEG;

    // 2) 位置：点云米制 (x, y, z)，按场景坐标轴映射
    //    three.js 是 Y-up：ROS 的 (x前, y左, z上) → 场景 (x, z, -y)
    model.position.set(car.pc_x ?? 0, car.pc_z ?? 0, -(car.pc_y ?? 0));

    // 3) 姿态：ROS 用 ZYX（yaw→pitch→roll），three.js 里显式指定顺序
    model.rotation.set(pitch, -yaw, roll, 'YXZ');

    // 4) 缩放
    model.scale.setScalar(car.model_scale ?? 1.0);

    scene.add(model);
  });
}
```

四个容易踩的点：

1. **缩放**只有一个来源：`car.model_scale`（不要在地图配置里再乘一次）；
2. **三轴偏移是「相加」**：`pc_roll + model_roll_offset`，不是替换；
3. **欧拉角顺序**：ROS 是 ZYX（yaw→pitch→roll），three.js 默认 XYZ —— 用 `rotation.set(..., 'YXZ')`
   或按你的场景调整；**符号也取决于坐标系**（Y-up 时 yaw 通常要取负）；
4. **位置**：`pc_x/pc_y/pc_z` 都是点云米制坐标，`pc_z` 现在有值，可以直接用来做模型离地高度。

> 前端若是 Cesium / 自研引擎，只要保证顺序：**先按 `pc_*` 定位 → 再叠加模型 offset → 最后乘 scale**，
> 具体轴映射按各自坐标系来。`pc_roll/pc_pitch` 一直都有上报（6DoF），之前只是只用了 `pc_yaw`。

---

## 26. 车辆在线 / 离线判定（`status` vs `online`）

### 26.1 问题

`cars.status` 是**持久化**字段（0关机 / 1空闲 / 2工作中 / 3暂停 / 4充电 / 5故障），
以前只有"人工设置"和"创建时写死 FREE"，**没有任何心跳判定**，于是：

- 工控机根本没开 → 仍显示「空闲」
- 一批从未上线的测试车 → 全部「空闲」
- 前端只能拿 `status != 0` 当作"在线"，统计结果不可信

### 26.2 现在的行为

`GET /api/cars/list`、`/api/maps/{id}/cars`、`PUT /api/cars/{id}/update` 等返回**新增 4 个字段**：

```json
{
  "status": 1,
  "status_effective": 1,          // 离线时强制为 0
  "online": true,
  "last_heartbeat": "2026-12-06T19:49:16",
  "offline_seconds": 0
}
```

| 字段 | 含义 |
|---|---|
| `online` | `last_heartbeat` 在 `CAR_OFFLINE_SECONDS`（默认 60s）内 → `true` |
| `status_effective` | 在线时 = `status`，**离线时 = 0（关机）** —— 前端直接用它显示 |
| `last_heartbeat` | 最后一次上报时间（没有上报过为 `null`） |
| `offline_seconds` | 距上次心跳多少秒（没有心跳为 `null`） |

后台定时任务（`register/timer.py: markOfflineCars`）：

```
每 CAR_OFFLINE_SCAN_SECONDS（默认 30s）扫一次：
  last_heartbeat 为空 或 早于 now-60s，且 status ∈ {1 空闲, 2 工作中, 3 暂停}
    → status = 0（关机）
```

- **不会覆盖**人工设置的「充电(4) / 故障(5)」；
- 车端重新上报时，若 `status == 0` 会自动恢复成 **1（空闲）**（见 `/report/car_status`）；
- 启动后 10 秒先扫一次，把历史脏数据清掉。

### 26.3 前端改法（一行）

```diff
- const label = car.status === 0 ? '关机' : (car.status === 1 ? '空闲' : ...);
+ const label = car.status_effective === 0 ? '离线' : (car.status_effective === 1 ? '空闲' : ...);

- const onlineCount = cars.filter(c => c.status !== 0).length;   // 旧的错误算法
+ const onlineCount = cars.filter(c => c.online).length;
```

### 26.4 配置

`core/config.py`：

| 配置 | 默认 | 说明 |
|---|---|---|
| `CAR_OFFLINE_SECONDS` | 60 | 超过多少秒没心跳算离线（车端 0.5s 一次上报，60s 很宽松） |
| `CAR_OFFLINE_SCAN_SECONDS` | 30 | 后台扫描间隔 |





---

## 27. 车端面板代理（前端遥控车辆）

车端有一块**网页面板**（`agv_client.mapui`，机器狗上是 `http://39.108.77.178:16004`），提供地图上传、建图、定位、导航、**键盘遥控**。
前端不直连这个端口，而是统一走本服务的代理：

```
浏览器 ──► /api/cars/{car_id}/panel/api/teleop/cmd ──► {panel_url}/api/teleop/cmd
        （JWT 鉴权）                                  （车端面板）
```

### 27.1 为什么走代理

| 好处 | 说明 |
|---|---|
| 统一鉴权 | 前端只认本服务 token，不用给每个客户端发面板端口 |
| 操作留痕 | 后端记录「谁在什么时候遥控了哪台车」（20Hz 的 `/api/teleop/cmd` 不记，避免刷屏） |
| 多车统一 | 每台车只是 `panel_url` 不同，前端代码不用改 |
| 端口收敛 | 面板端口只需对**后端**可达（frp / 内网），不必对公网全开 |

### 27.2 配置（管理员）

```http
PUT /api/cars/3/update
{
  "panel_url": "http://39.108.77.178:16004",
  "panel_auth": "user:password"        // 面板没设密码就不传
}
```

| 字段 | 说明 |
|---|---|
| `panel_url` | 面板根地址，必须 `http://` / `https://`，末尾斜杠会自动去掉；传 `null` 表示关闭代理 |
| `panel_auth` | 面板 Basic Auth，格式 `user:password`；**不会下发给前端**（列表只返回 `has_panel_auth`） |

车辆输出新增：

```json
{
  "panel_url": "http://39.108.77.178:16004",
  "panel_ready": true,
  "has_panel_auth": false
}
```

### 27.3 代理接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/cars/{id}/panel/` | 面板页面（HTML，内部 `/api/...` 已自动改写成代理路径，可直接 iframe） |
| GET | `/api/cars/{id}/panel/api/teleop/status` | 链路状态、前方障碍、机身高度、速度倍率 |
| POST | `/api/cars/{id}/panel/api/teleop/ready` | 一键就绪（切手动速度源 + 启用遥控） |
| POST | `/api/cars/{id}/panel/api/teleop/cmd` | 速度指令，**建议 10~20Hz** |
| POST | `/api/cars/{id}/panel/api/teleop/speed` | 速度倍率 `{"scale": 1.0}`（0.2~1.6） |
| POST | `/api/cars/{id}/panel/api/teleop/stop` | 停止 |
| POST | `/api/cars/{id}/panel/api/ros/service` | 调白名单 ROS 服务（stand / lie_down / enable 等，需 `confirm`） |

其余路径一律透传（方法 / query / body / 状态码 / Content-Type）。

### 27.4 前端遥控最小流程

```js
const base = `/api/cars/${carId}/panel`;

// 1) 就绪（把 safety_mux 速度源切到手动 + 启用遥控发布）
await fetch(`${base}/api/teleop/ready`, { method: 'POST' });

// 2) 站立 + 使能（危险操作需要 confirm）
await fetch(`${base}/api/ros/service`, {
  method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({ name: '/go2_bridge/stand' })
});
await fetch(`${base}/api/ros/service`, {
  method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({ name: '/go2_bridge/enable', args: '{data: true}', confirm: true })
});

// 3) 遥控（按住 → 20Hz 发；松开 → 发 0）
//    vx/vy/wz 是 -1~1 的归一化值，实际速度 = 值 × 基准值 × 倍率
const timer = setInterval(() => {
  fetch(`${base}/api/teleop/cmd`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ vx: 1.0, vy: 0, wz: 0 })     // 前进
  });
}, 50);

// 4) 松手 / 离开页面
clearInterval(timer);
fetch(`${base}/api/teleop/cmd`, { method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({ vx: 0, vy: 0, wz: 0 }) });
```

> ⚠️ 车端 **0.6 秒收不到新指令就自动归零**，所以必须持续发（松手时发 0 或直接停发都安全）。

### 27.5 速度含义

```
实际下发 = 归一化值(-1~1) × 基准值 × 倍率
基准值：vx 0.30 m/s、vy 0.30 m/s、wz 0.60 rad/s；倍率 0.2 ~ 1.6
```

`/api/cars/{id}/panel/api/teleop/status` 的 `limits` 字段就是当前生效上限，可直接展示。

### 27.6 安全性

- 只转发到 `panel_url` 的 **同一 origin**，路径穿越 / 绝对 URL 会被拒绝；
- 上游错误码原样返回（405/404 等），连接失败返回 **502** 并提示检查 frp 隧道；超时返回 **504**；
- 前端拿不到 `panel_auth`，也拿不到车端任何凭据；
- 遥控类高频接口不写业务日志，其余接口记录操作人。

### 27.7 车端面板端口

| 车 | 面板本地 | frp 公网端口 | 说明 |
|---|---|---|---|
| 机器狗 | `127.0.0.1:8088` | `39.108.77.178:16004` | 需在阿里云安全组放行 TCP 16004（若只给后端用，可不放行） |
| 轮椅 | 同 | 待分配 | 上线后再配 |



---

## 28. 路线来源与精修：轨迹记录 / 手动画线 / 手动精修

一条路线（`paths.node_chain`）的节点支持三种：

| 节点类型 | 结构 | 来源 |
|---|---|---|
| `site` | `{"type":"site","id":1}` | 站点（带停靠/发车配置） |
| `waypoint` | `{"type":"waypoint","id":2}` | 预先标好的路径点 |
| `point` | `{"type":"point","x":1.2,"y":3.4}` | **点云米制坐标**（手画 / 轨迹记录 / 精修都是这种） |

### 28.1 记录车辆实际走过的路线（trace）

车辆上报的 `pc_x / pc_y / pc_yaw`（0.5s）会被自动累加成一条轨迹。

```http
POST /api/cars/5/trace/start          {"map_id": 32}    # map_id 可省：默认取该车 pc_map_id
GET  /api/cars/5/trace/status                            # {recording, map_id, duration, count, last}
POST /api/cars/5/trace/stop           {"min_dist": 0.3, "max_points": 2000,
                                       "name": "停车场-环线", "path_type": "折线",
                                       "is_temp": false, "bind_car": true}
```

`stop` 的行为：

- **抽稀**：相邻保留点距离 < `min_dist`（默认 0.3m）的丢掉 → 顺带去掉静止点 / 重复点；
  点数超过 `max_points` 再等间隔抽到上限（首尾保留）；
- 返回 `{car_id, map_id, raw_count, count, points:[{t,x,y,yaw}, ...]}`；
- 如果传了 `name`，**顺便创建一条路线**：`node_chain` 全部是 `{"type":"point","x":..,"y":..}`，
  `map_id` = 记录的地图，`car_id` = 该车（`bind_car=false` 则不绑），返回里带 `path_id`；
- 记录期间，`pc_map_id` 与记录地图不一致的上报点会被丢弃（换图/定位异常不会污染轨迹）；
- 同一辆车同一时刻只能有一个记录；记录只存进程内存（重启丢失），属于短操作。

### 28.2 手动在地图上画线

前端在栅格/点云图上取点 → 用坐标换算接口把像素转成点云米制：

```http
GET /admin/maps/32/coords?px=1198.6&py=192.9        # → {x, y, lon, lat, px, py}
```

然后把点列存成路线：

```http
POST /admin/paths/
{
  "name": "手画线", "path_type": "折线", "map_id": 32,
  "node_chain": [
    {"type":"point","x":4.6,"y":0.56},
    {"type":"point","x":8.0,"y":2.1}
  ]
}
```

> 画线只依赖「栅格像素 ↔ 点云坐标」换算（与车端定位精度无关）；
> 车端执行时用的是同一张地图的坐标，所以线画在哪，车就按那张图的坐标走。

### 28.3 手动精修（拖点后保存）

```http
PUT /admin/paths/{path_id}/points
{ "points": [ {"x":4.6,"y":0.56}, {"pc_x":8.0,"pc_y":2.1}, {"type":"waypoint","id":3} ] }
```

- `{"x":..,"y":..}` 或 `{"pc_x":..,"pc_y":..}` → 存成 `point` 节点（点云米制坐标）；
- `{"type":"site","id":N}` / `{"type":"waypoint","id":N}` → 原样保留（站点/路径点引用不会被破坏）；
- **整体替换** `node_chain`；空数组、缺点坐标 → 400；
- 返回更新后的路线（含 map 信息、节点回填 `pc` 与 `loc`）。

> 等价的通用写法：`PUT /admin/paths/{path_id}` 传 `{"node_chain":[...]}`（两者都校验合法 node_chain）。

