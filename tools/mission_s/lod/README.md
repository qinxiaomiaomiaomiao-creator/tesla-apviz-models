# 五车原始网格核对与独立 UV2 试验

保留历史目录名 `lod`。默认只读核对 Mission S HQ 5、G 63、Huayra 和两款 FXX-K Evo 的全精度网格，保留原始三角形、顶点与拓扑。工具链不执行减面。UV2 数据独立生成，正式资源不会被写入。

## 核对与烘焙

使用 Python 3.12，在仓库根目录执行以下命令。输入可换成同结构的外部源目录。每次执行使用尚未创建的输出目录，且应位于输入目录之外。

```sh
WORK="$(mktemp -d)"
TOOLS=tools/mission_s/lod
python3.12 -m venv "$WORK/venv"
PY="$WORK/venv/bin/python"
"$PY" -m pip install -r "$TOOLS/requirements.txt"

"$PY" "$TOOLS/pilot.py" --source models/missionshq4/resources --out "$WORK/check"
for id in missionshq4 g63 huayra fxxkevo fxxkice; do
    "$PY" "$TOOLS/pilot.py" --source "models/$id/resources" \
      --out "$WORK/$id" --bake --size 2048
done
```

不带 `--bake` 时只生成 `stats.json`，记录每个表面的顶点和三角形数量、源文件摘要及输入复核结果。工具自动识别车型，会拒绝三角形数量与原版不符的不透明网格。每个源网格只统计一次。初始场景中的重复绘制和隐藏节点另见 `tools/audit.py`。

开启 `--bake` 时，工具将不透明部件原有的金属度、粗糙度和环境遮蔽值直接插值到 UV2 纹理。灯组、玻璃及地面继续使用各自原来的材质。此阶段不重新计算光照。

- `AOMetalRough.png` 是线性 RGBA8 数据图，四通道依次为金属度、粗糙度、有效标记和 AO。按原尺寸、双线性过滤、边缘钳制读取，关闭 sRGB 转换和 mipmap。2048 原始像素占 16 MiB，超出 8 MB 暂定贴图预算。压缩、缩放或生成 mipmap 都需重新测量误差。
- `*.npz` 保存浮点 UV2 坐标、16 位局部索引 `indices` 和原始顶点映射 `source_vertex`。按 `stats.json` 中 `first_triangle` 的顺序拼接每块的 `source_vertex[indices]` 即可还原原始三角形索引。写入后会逐项复核索引、顺序、绕序和 UV2。超过 65,535 个顶点时仅拆分 UV2 数据，保留全部原始面。
- 默认 `--size 1024` 生成仅含空间展开的对照图。选择 `--size 2048` 时会再检查每个三角形的三个顶点、三条边的中点和重心。有效标记须大于 0.92，金属度和粗糙度的绝对误差须分别低于 0.004，AO 误差须低于 0.02。七点测试不能保证三角形内部每个位置的误差。
- 未通过这些检查或不覆盖纹素中心的同材质小面使用纹理底部的 AO 查表区。该区域按原顶点值插值，不产生新的空间遮蔽细节。材质混合且无法可靠转移的面使用原顶点属性。保留原始 `UV.x` 作为车漆及碳纤维的材质类别，避免量化后误分类。

## GLES2 着色器回读

设置 `GODOT` 为桌面 Godot 3.2.2 可执行文件路径，Linux 无显示器时可用 Xvfb。在同一终端运行以下命令。

```sh
"$PY" "$TOOLS/readback.py" --godot "$GODOT" \
  "$WORK/missionshq4" "$WORK/g63" "$WORK/huayra" "$WORK/fxxkevo" "$WORK/fxxkice"
```

`uv2_example.shader` 演示如何从 `ao_metal_rough` 读取数据，输入 UV2 必须保留 float32。设置 `show_fields=true` 时，RGB 直接显示金属度、粗糙度和 AO。若使用独立计算的新 AO，可将 `max_ao_delta` 设置为 1.01，避免因新旧 AO 不同而触发回退。保留材质误差和有效性保护。

`readback.py` 在临时工程中用上述着色器测试每车七个真实纹理采样点及一个顶点回退点。程序比较渲染结果与 CPU 双线性采样，任一通道超过 2/255 即失败。结果写入 `gles2-readback.json`。这项检查仅验证数据读取，原厂包和实车性能仍须独立验证。

## 离线结果的解读

以下为五车原始网格的实跑结果。空间展开覆盖率按至少覆盖一个纹素中心的三角形面积计算。经误差筛选后保留空间 UV2 的面积占比单独列出，余下面积主要使用原 AO 查表。所有比例均按各部件实际几何表面积统计，未按屏幕可见面积加权。

| 车型 | 不透明三角形 | 1024 初始覆盖 | 2048 初始覆盖 | 2048 保留空间 UV2 | 查表面数 | 顶点回退面数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mission S HQ 5 | 326,619 | 87.7% | 98.1% | 76.3% | 178,914 | 61 |
| G 63 | 273,858 | 82.6% | 95.5% | 29.4% | 238,979 | 0 |
| Huayra | 306,452 | 83.2% | 97.9% | 69.8% | 192,913 | 0 |
| FXX-K Evo 红 | 258,499 | 86.4% | 98.1% | 67.4% | 150,373 | 0 |
| FXX-K Evo 冰蓝 | 259,371 | 86.3% | 98.0% | 67.8% | 151,375 | 0 |

Mission S 的 `MS_Body` 与 `MS_Body2` 各需两个 UV2 数据块。G 63 的小面和材质边界较多，大部分面积仍依赖原 AO 查表。任何重新烘焙的空间 AO 都需单独报告有效范围。

## 按纹素计算局部 AO

以下步骤在 2048 版空间展开区域内追踪短距离遮蔽射线，不改动源模型、材质分类、查表区或回退区。先完成上述五车烘焙，再在同一个环境中运行。Embree 仅此步骤需要。

```sh
"$PY" -m pip install embreex==4.4.0.post1
for id in missionshq4 g63 huayra fxxkevo fxxkice; do
    "$PY" "$TOOLS/trace.py" --source "models/$id/resources" \
      --uv2 "$WORK/$id" --out "$WORK/traced/$id" --rays 24
done
```

`trace.py` 对照源网格摘要和三角形索引，通过重心坐标插值采样位置与法线。车身与活动面板采用关闭姿态，在局部坐标系中单独计算轮组，避免同一原点上重叠的车轮相互遮挡。每个有效纹素向半球发射 24 条射线，以距离平方衰减计算遮蔽，再按 1∶1 混合原有 AO 和新采样。该比例是对照版参数。固定烘焙无法实时更新开门后的遮挡。

新目录的 `trace.json` 记录参与射线计算的纹素数及 AO 变化，`AOMetalRough.png` 沿用原始 UV2 布局和 RGB 通道。按[完整模型演示](demo.md)将同一车型的 `$WORK/traced/$id/AOMetalRough.png` 传入 `--texture`。保持车身 UV2 为 32 位浮点，检查同一机位的原始顶点版与烘焙版。没有通过空间展开检查的小面不会获得新遮蔽细节。
