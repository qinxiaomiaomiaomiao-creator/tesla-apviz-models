# 五车贴图与材质

环境图的四个镜面反射档位分别使用 0.08、0.23、0.44 和 0.72 的粗糙度，另有一张漫反射图。每张以 512×512 单独生成 mipmap，避免原纵向图集在缩小时混入相邻档位。车身使用六个纹理采样器，玻璃共享前两张环境图。碳纤维纹理允许重复，环境和接地阴影使用边缘钳制。接地阴影从 DXT5 的 alpha 通道读取。

## 重建贴图

使用 NumPy 和 Pillow 生成输入，使用带 S3TC 编码器的 Godot 3.x 桌面编辑器生成资源。本次使用 NumPy 2.0.2、Pillow 11.3.0 和 Godot 3.5.3，读取和渲染使用 Godot 3.2.2。将 `GODOT_ENCODER` 设为编辑器可执行文件的绝对路径，在仓库根目录运行。

```sh
set -eu
work=$(mktemp -d)
for id in missionshq4 g63 huayra fxxkevo fxxkice; do
    dir="$work/$id"
    flags=
    if [ "$id" != missionshq4 ]; then flags=--surfaces-only; fi
    python3 tools/mission_s/lighting.py "$dir" --model "$id" $flags
    cp tools/mission_s/encode.gd "$dir/"
    printf 'config_version=4\n[application]\nconfig/name="Vehicle textures"\n' > "$dir/project.godot"
    "$GODOT_ENCODER" --path "$dir" --video-driver GLES2 --audio-driver Dummy --no-window -s encode.gd $flags
    if [ "$id" != missionshq4 ]; then cp "$work"/missionshq4/Studio*.stex "$dir/"; fi
    echo "$dir"
done
```

每次应看到 `ENCODE_OK`。每车各有七个 `.stex`，对应 `models/<id>/resources/Ego/<车型目录>/HQ/`。五车共用灯光数据，阴影以本车的轮距、轮宽和前后轴位置计算。正式车型的金属度、粗糙度和 AO 仍取自原始 UV 与顶点色。单独的 [UV2 与射线 AO 工具](lod/README.md)在外部目录生成对照版。

## 验证

- 运行 `python3 tools/check_shaders.py --godot "$GODOT_322" .`，用桌面 GLES2 逐车加载材质并绘制测试立方体。Linux 无桌面时可用 `xvfb-run -a`。此项只检查着色器与材质绑定。
- 同一车、同一机位比较 DXT1、模拟 RGB565 和未压缩 RGB8，只替换五张环境图。模拟版按 5/6/5 位量化每级 mip 的颜色，再存入 RGB8。模拟结果只比较量化效果。五张 DXT1 环境图像素共 873,880 字节，未压缩 RGB8 共 5,242,875 字节。
- 日间九个机位和状态按与空背景任一通道相差超过 4 的像素统计。以 RGB8 为基准，五车 DXT1 平均绝对通道误差为 0.33–0.59（8 位），模拟 RGB565 为 0.20–0.42。DXT1 局部渐变仍可能有色块。此结果不衡量实车性能。
- `python3 tools/mission_s/probe.py --output /tmp/mission-probes .` 生成两组[独立测试资源](../../docs/capabilities.md)。背面剔除会改变舱盖背面的可见性，正式订阅保持双面。
