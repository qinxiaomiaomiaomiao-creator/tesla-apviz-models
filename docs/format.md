# 模型仓库格式

适用于给[车辆模型](https://github.com/qinxiaomiaomiaomiao-creator/MCU2-Model-Manager)车机应用订阅的仓库，GitHub 和 GitLab 都可以。本仓库就是一个例子。

## 目录

```text
README.md
apviz.json                    # 清单，每个模型一项
models/<id>/resources/        # 与原厂包不同的文件，路径与 ap_visualization.zip 内一致（含隐藏的 .import/）
models/<id>/preview/          # spin_00…35.jpg 环绕图（每 10° 一张），shot_*.jpg 状态图，960×600
```

- `<id>`：小写字母和数字，发布后不再改，例如 `rb22`、`sf26`。应用靠它认出是同一个模型。
- 只放 `Ego/` 和 `.import/` 下的文件。不要放完整的 `ap_visualization.zip`、源模型、参考照片或原厂文件。
- 不能删除原厂包里的文件。
- 同一时间只用一个模型，所以各模型在包内可以都用 `Ego/F1/` 这样的路径，不会冲突。
- 版本按 `1.0`、`1.1` 递增。**修改 resources/ 必须升版本**。仅压缩预览图时重新生成清单即可。
- 管理器的内置源按提交下载所选车型，刷新列表仅需每车一张封面，详情页再取其他预览。旧版与第三方订阅仍可能下载整库。

## `apviz.json` 里手写的部分

```json
{
 "id": "sf26", "name": "F1 SF-26", "version": "1.0", "author": "DooperJ",
 "description": "两句话以内：是什么车，有哪些动作。",
 "changes": "这一版改了什么，一句话。",
 "requires": {
  "cars": ["MODEL_3"],
  "base_sha256": ["de19bdb307f9d75a5684745602d7da0356d2a789592e6d827d0462460f74bcce"]
 },
 "root": "models/sf26/resources", "pictures": "models/sf26/preview",
 "shot_titles": {"shot_flaps": "前后翼"}
}
```

- `base_sha256`：在哪些原厂包上测试过。车机的原厂包不在其中时仍可使用，但应用会标出“当前系统版本未测试”，并在切换前提醒。
- `wheels`：可以不写。写了就只允许这些轮毂配置的车使用；更好的做法是让模型不受轮毂配置影响，见下文。
- `files`、`needs`、`preview`、`download_size` 由工具填写，不要手改。`needs` 是模型用到的原厂文件；车机的原厂包里缺少任何一个，或模型没有替换任何原厂文件，应用就不允许使用。

- `preview.tire.day` 和 `preview.tire.night` 引用同一张 600×500 透明 PNG。按路径只计算一次。清单的 `download_size` 是兼容旧管理器的压缩估算值。按文件的下载量见审计报告。
- 原厂包未经实车确认时，`base_sha256` 保持 `["untested"]`。

## 兼容不同固件和轮毂

- **轮毂**：车辆脚本会按轮毂配置加载 `Ego/Wheels/` 里的场景。在 `Ego/3/Model_3.tscn` 的根节点上、`wheel_type` 之前写 `wheel_model_path_override = "res://…"`，就始终加载自己的车轮。转向和滚动作用在四个 `Wheel_*_Spatial` 节点上，不受影响。
- **固件**：节点路径写错或缺少时，原厂脚本不会报错，只是对应的灯不亮。`2025.45` 与 `2026.26` 的差别：旧版的后雾灯和倒车灯各只有一个节点（`fog_rear_lights_global_path`、`reverse_lights_global_path`），尾灯和后转向灯没有单独的节点。本仓库的模型用各自的 `Lamps.gd` 或 `MS_Lamps.gd` 处理，在新版上它什么都不做。

## 导入一个成品包

需要您自己车上的原厂 `ap_visualization.zip` 和 `/usr/bin/godot`，本仓库不提供。渲染预览图还要用到 `Xvfb`、Python 3 和 Pillow。

```sh
# 先在 apviz.json 写好该模型的条目
BASE=<原厂包> GODOT=<车机的 godot> tools/import_model.py . <id> <成品包>
tools/pack.py --check .
```

它从成品包里取出与原厂包不同的文件，渲染预览图，更新清单。成品包缺少原厂文件，或改动了 `Ego/`、`.import/` 以外的文件，会报错。手工改过文件或图片后，运行 `tools/pack.py .` 更新清单。
