# Tesla 车机 AP 可视化自车模型

> [!IMPORTANT]
> **仅适用于 Intel Atom（MCU2）车机的 Tesla Model 3**（不适用于 AMD Ryzen / MCU3 车机及其他车型）。

本库收录个人制作的车辆可视化模型。所有条目均为增量资源，不含原厂资源包。当前版本只完成桌面离线验证，清单标记为 `untested`。不能据此确认实车兼容性或运行性能。

## 模型目录

| 模型 | 版本 | 类型 | 预览 |
| --- | --- | --- | --- |
| [Mission S HQ 5 · 珍珠白](models/missionshq4) | 0.4 | 纯模型 | [环视](models/missionshq4/preview/spin_00.jpg) · [开门](models/missionshq4/preview/shot_doors.jpg) |
| [Pagani Huayra Coupé · 蓝碳玻璃后盖](models/huayra) | 0.4 | 纯模型 | [环视](models/huayra/preview/spin_00.jpg) · [开门](models/huayra/preview/shot_doors.jpg) |
| [Mercedes-AMG G 63 · 亮黑](models/g63) | 0.2 | 纯模型 | [环视](models/g63/preview/spin_00.jpg) · [开门](models/g63/preview/shot_doors.jpg) |
| [Ferrari FXX-K Evo · 赛车红](models/fxxkevo) | 0.2 | 纯模型 | [环视](models/fxxkevo/preview/spin_00.jpg) · [开门](models/fxxkevo/preview/shot_doors.jpg) |
| [Ferrari FXX-K Evo · 金属冰蓝](models/fxxkice) | 0.3 | 纯模型 | [环视](models/fxxkice/preview/spin_00.jpg) · [开门](models/fxxkice/preview/shot_doors.jpg) |

| AMG G 63 | FXX-K Evo 赛车红 | FXX-K Evo 金属冰蓝 |
| --- | --- | --- |
| ![亮黑](models/g63/preview/spin_00.jpg) | ![赛车红](models/fxxkevo/preview/spin_00.jpg) | ![金属冰蓝](models/fxxkice/preview/spin_00.jpg) |

G 63 使用亮黑车身与深咖棕座椅，四门、机盖和侧开尾门可以独立展示。两款 FXX-K Evo 采用相同的前进气口、内凹侧面和蝶翼门结构。冰蓝版有独立的金属漆反射和前盖三色装饰。

## Huayra Coupé 蓝碳玻璃后盖

| 侧面 | 玻璃后舱盖 |
| --- | --- |
| ![蓝碳侧面](models/huayra/preview/spin_05.jpg) | ![透明玻璃后盖与 V12 发动机舱](models/huayra/preview/spin_18.jpg) |

纯模型 0.3 改用曲面玻璃后盖，透过玻璃可以看到 V12 展示舱。车侧和扰流板去掉了黑色描边。

[索引](apviz.json) 记录版本、相对路径、依赖和文件摘要。每个条目在 `models/<id>/` 下分别存放 `resources/` 和 `preview/`。详见[仓库格式](docs/format.md)。

## Mission S HQ 5

> [!IMPORTANT]
> **Mission S HQ 5** 在电脑上完成了渲染验证。原厂资源、Atom 性能、原车状态联动和恢复流程仍待验证。

| 前灯开启 | 车门打开 |
| --- | --- |
| ![前灯开启](models/missionshq4/preview/shot_lights.jpg) | ![车门打开](models/missionshq4/preview/shot_doors.jpg) |

HQ 5 纯模型沿用 `missionshq4` 编号和目录，覆盖原 HQ 4。珍珠白车身搭配五孔银灰轮圈、红色卡钳和暖棕双色内饰。重做了蜂窝格栅、四点式灯腔与制动组件，保留原有车门、舱盖动画和灯态脚本。

[59 项增量资源](models/missionshq4/resources)及 [36 张环绕图与 6 张状态图](models/missionshq4/preview)由根目录清单索引。预览在 Apple Silicon Mac 上使用 Godot 3.2.2 桌面 GLES2 路径渲染，分辨率 960×600。离线场景临时替代了 15 项原厂依赖和两个隐藏气流节点，提交的模型保留原始依赖和节点。预览结果仅代表离线环境。

### 0.4 的变化

- 初始场景的可见三角面从 408,441 降到 116,214。四个车轮共用同一份 7,900 面网格。玻璃、车身和车轮保留双面渲染，避免开舱时露出缺口。
- 五档环境图分别以 512×512 DXT1 存储，避免不同粗糙度在缩小采样时混合。碳纤维和 1024×512 接地阴影加入多级贴图。十二个不透明部件通过 UV2 共用 1024×1024 材质图。
- 模型资源 5.23 MB，其中纹理数据约 2.98 MB。预览含胎压图 2.30 MB。初始可见 43 个网格实例，开大灯或雾灯时可达 46 个，超过暂定的 45 个。帧率、首帧时间和显存需要上车实测。

## 检查和工具

```sh
python3 -m pip install zstandard==0.25.0
python3 tools/pack.py --check .
python3 -m unittest discover -s tests
python3 tools/audit.py --baseline .
python3 tools/audit.py --json . > /tmp/apviz-audit.json
```

严格模式按 [budgets.json](budgets.json) 逐项检查，超预算时返回非零。其余四款车仍有超预算项。CI 用 `--baseline` 逐项列出现有例外并阻止超出上限的改动，Mission S 没有例外。计数只代表初始画面。所有尺寸按十进制 MB 计算，纹理数据以 GPU 支持对应压缩格式为前提。

[模型格式](docs/format.md) · [贴图生成和验证](tools/mission_s/README.md) · [减面与 UV2 烘焙](tools/mission_s/lod/README.md) · [P 挡实测记录和预算草案](docs/capabilities.md)

## 免责声明

- 本项目为个人非商业车迷自制 Mod，仅供学习与技术研究。
- 本项目与 Tesla, Inc.、Red Bull Racing、Scuderia Ferrari 及涂装中出现的任何品牌均无任何官方关联。
- 修改车机系统文件存在风险，操作前请充分理解步骤并自行承担相关后果。
