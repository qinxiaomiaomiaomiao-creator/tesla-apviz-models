# Mission S HQ 5 贴图与材质

0.4 的资源在 `models/missionshq4/resources/Ego/MissionS`。五张环境图分别存储粗糙度 0.08、0.23、0.44、0.72 的镜面反射和一档漫反射。每张独立生成 mipmap，避免原纵向图集在远处混入相邻档位。车身和玻璃共享前两张图。车身材质共使用七个纹理采样器，实车支持情况仍待确认。

## 重建贴图

先按 [减面与烘焙](lod/README.md) 生成 `$WORK/lod/AOMetalRough.png`。只重建环境、阴影和碳纤维时可省略复制材质图的命令。用支持 S3TC 压缩的 Godot 3.x 桌面编辑器，设置 `GODOT_ENCODER` 为可执行文件绝对路径。0.4 使用 Godot 3.5.3 编码，由 Godot 3.2.2 读取和渲染。生成灯光图的 Python 环境为 NumPy 2.0.2 和 Pillow 11.3.0。

```sh
lighting=$(mktemp -d)
python3 tools/mission_s/lighting.py "$lighting"
cp "$WORK/lod/AOMetalRough.png" "$lighting/"
cp tools/mission_s/encode.gd "$lighting/"
printf 'config_version=4\n[application]\nconfig/name="HQ5 textures"\n' > "$lighting/project.godot"
"$GODOT_ENCODER" --path "$lighting" --video-driver GLES2 --audio-driver Dummy --no-window -s encode.gd
```

以 `ENCODE_OK` 为成功标志。使用 0.4 的车身、玻璃和阴影材质文件及着色器。把生成的八张 `.stex` 放入**工作副本**的 `Ego/MissionS/HQ/`。接地阴影改用 DXT5 的 alpha 通道。材质图的 alpha 存储高模 AO，RGB 存储金属度、粗糙度与有效性。UV 中的材质标签继续控制珍珠漆、编织纹与金属细节，减少压缩带来的分类错误。

## 验证

- 运行 `python3 tools/check_shaders.py --godot "$GODOT_322" .`。该脚本逐车加载目录中的材质，用桌面 GLES2 强制绘制测试立方体。Linux 无桌面时用 `xvfb-run -a`。检查只覆盖着色器和材质绑定。
- 生成[两组对照数据](../../docs/capabilities.md)时运行 `python3 tools/mission_s/probe.py --output /tmp/mission-probes .`。简化材质与背面剔除各自只替换车身着色器，输出目录不含可订阅的清单。
- 0.4 离线验证包含日夜灯光、车门和舱盖动作。全局背面剔除会改变舱盖背面的可见性，因此常规版保留双面绘制。比较环境图时，用 RGB8 表示 RGB565 的量化结果，Godot 3.2.2 未直接提供 RGB565 格式。这个试验不代表实际显存占用。
- 需要核对帧率和显存时使用原厂包与对应硬件。支持 S3TC 时八张贴图的数据共 2,982,032 字节。驱动解压回退、运行时开销和其他场景资源均未计入。
