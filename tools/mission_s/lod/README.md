# Mission S HQ 5 减面与 UV2 烘焙

这个离线工具只处理 Mission S HQ 5 的完整网格。输入为另行准备的 `missionshq4/resources` 目录，结构参照版本 0.3。它接受原始单张环境图或已分成五张环境图的材质。不要输入已减面的资源，也不要放入整包原厂文件。

## 运行

准备 Python 3.12、C++ 编译器和 Godot 3.2.2 桌面编辑器。部分平台需要编译 meshoptimizer。打包脚本通过 GLES3 保存并回读网格，效果验证使用 GLES2。无显示器的 Linux 环境可用 Xvfb。

在仓库根目录设置 `HQ5_SOURCE` 指向外部高模的 `resources`，`GODOT` 指向编辑器可执行文件，然后运行以下命令。

```sh
WORK="$(mktemp -d)"
python3.12 -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install -r tools/mission_s/lod/requirements.txt
"$WORK/venv/bin/python" tools/mission_s/lod/pilot.py \
  --source "$HQ5_SOURCE" --out "$WORK/lod" --godot "$GODOT" --bake
```

输出路径必须是尚不存在的新目录。工具复制输入再处理 16 个单表面网格，保留灯组、节点和动画。轮圈高光面和中心徽标优先保形。省略 `--bake` 可单独评估减面效果。程序不会编辑目录清单、发布模型或与车辆通信。

## 检查输出

- `resources/` 可用于本地对比。带 `--bake` 时，12 个不透明部件共用一张 1024×1024 的 UV2 贴图。玻璃和阴影保留各自的着色器。
- `AOMetalRough.png` 位于输出根目录。RGBA 分别表示金属度、粗糙度、投影有效性、环境遮蔽。工具从高模顶点转移原有数值，不会重新计算光线遮蔽。极小图块和材质边缘可以回退到顶点值。材质类别继续使用原始 UV.x，避免纹理压缩改变珍珠漆、碳纤维或金属标签。
- `resources/Ego/MissionS/HQ/AOMetalRough.stex` 是无损、中间调试用的单层贴图。接入压缩版时，把输出根目录的 PNG 放到其余灯光 PNG 所在的临时编码工程，用上一级的 `encode.gd` 编码，再用带 mipmap 的 DXT5 文件替换该中间文件。不要把 PNG 复制到模型资源目录。
- `stats.json` 记录源网格摘要、减面前后的三角形、顶点和面积，以及烘焙覆盖情况。模型大小按中间结果计算。完成压缩后需重新统计。

`all_mesh_variants` 把每个轮子计四次、前后制动器各计两次，其余网格各计一次，包含互斥灯态。初始场景的可见数量应使用 `tools/audit.py` 统计。单个网格不得超过 65,535 个顶点。测试时还要检查开灯、开门、舱盖、车轮和轮拱边缘。桌面场景中的三角形计数不能证明车机帧率或原厂包兼容性。
