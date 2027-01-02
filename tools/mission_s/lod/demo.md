# 五车 UV2 整车演示

`demo.py` 把单车的原始资源、UV2 数据和材质图组装到新的外部目录。它只修改演示副本。正式车型仍使用原网格和顶点属性。

## 生成演示资源

在仓库根目录按[烘焙说明](README.md)准备 `PY`、`TOOLS`、`WORK` 和五车的 2048 版 UV2 数据。将 `GODOT` 设为桌面 Godot 3.2.2 可执行文件。封装时需要 GLES3，因为 Godot 3.2.2 的 GLES2 后端无法可靠回读顶点缓冲。整车显示使用 GLES2。

以下命令选用 `trace.py` 输出的同一套 UV2 布局和 24 射线 AO。若射线烘焙结果位于其他目录，只需调整 `--texture`。每次构建使用新的输出目录。

```sh
for id in missionshq4 g63 huayra fxxkevo fxxkice; do
    "$PY" "$TOOLS/demo.py" --godot "$GODOT" \
      --source "models/$id/resources" --uv2 "$WORK/$id" \
      --texture "$WORK/traced/$id/AOMetalRough.png" \
      --out "$WORK/demo/$id"
done
```

若要单独核对顶点属性转入纹理后的表现，省略 `--texture`。下面的命令不会覆盖上一组演示。

```sh
"$PY" "$TOOLS/demo.py" --godot "$GODOT" \
  --source models/missionshq4/resources --uv2 "$WORK/missionshq4" \
  --out "$WORK/transfer/missionshq4"
```

每车生成 `resources/` 和 `demo.json`。前者与原车型的资源目录结构相同，可作为已有桌面预览工程的资源输入，仍依赖宿主场景及其脚本。后者记录分块、三角形数量、输入贴图摘要、AO 阈值和回读结果。演示目录不包含可独立启动的原厂工程。

## 核对范围

- 程序核对每个不透明网格与烘焙时的 SHA-256。它按原顺序逐三角形检查顶点映射和绕序，将原始 24 字节顶点记录直接复制到新网格，末尾追加两个 float32 UV2 分量。位置、压缩法线、颜色以及原 UV 均保留原有位值。引擎保存后再按字节复核所有顶点和索引。
- 展开接缝会增加顶点，三角形数量保持不变。每个表面最多 65,535 个顶点。此次五车共处理 82 个不透明网格，生成 84 个表面。Mission S HQ 5 的 `MS_Body` 与 `MS_Body2` 各拆为两个表面，场景中对应的 `material/1` 与 `material/0` 引用同一车身材质。
- `HQ/AOMetalRough.stex` 按原尺寸使用线性 RGBA8、边缘钳制和双线性过滤，关闭 mipmap。金属度、粗糙度和 AO 参与光照。车漆、碳纤维和饰件分类保留原始 `UV.x` 标签。有效标记不高于 0.92，或金属度、粗糙度任一偏差达到 0.004 时，回退到原顶点属性。
- 默认材质图对 AO 使用 0.02 的偏差阈值。指定 `--texture` 时该值放宽到 1.01，允许射线烘焙的 AO 与旧值明显不同。请使用同车同次展开的 RGBA8 数据图，仅凭尺寸不能确认图块对应关系。

本次桌面 Godot 3.2.2 GLES2 验证涵盖五车的日夜预览，每组检查 11 对动作与灯态画面。每张 2048×2048 的 RGBA8 纹理额外占用 16 MiB，超出当前正式车型的纹理预算。渲染结果不能证明车机兼容性或帧率。
