# Tesla 车机 AP 可视化自车模型

> [!IMPORTANT]
> **仅适用于 Intel Atom（MCU2）车机的 Tesla Model 3**（不适用于 AMD Ryzen / MCU3 车机及其他车型）。

本库收录个人制作的车辆可视化模型。所有条目均为增量资源，不含原厂资源包。当前版本只完成桌面离线验证，清单标记为 `untested`。不能据此确认实车兼容性或运行性能。

## 模型目录

| 模型 | 版本 | 类型 | 预览 |
| --- | --- | --- | --- |
| [Mission S HQ 5 · 珍珠白](models/missionshq4) | 0.5 | 纯模型 | [环视](models/missionshq4/preview/spin_00.jpg) · [开门](models/missionshq4/preview/shot_doors.jpg) |
| [Pagani Huayra Coupé · 蓝碳玻璃后盖](models/huayra) | 0.5 | 纯模型 | [环视](models/huayra/preview/spin_00.jpg) · [开门](models/huayra/preview/shot_doors.jpg) |
| [Mercedes-AMG G 63 · 亮黑](models/g63) | 0.3 | 纯模型 | [环视](models/g63/preview/spin_00.jpg) · [开门](models/g63/preview/shot_doors.jpg) |
| [Ferrari FXX-K Evo · 赛车红](models/fxxkevo) | 0.3 | 纯模型 | [环视](models/fxxkevo/preview/spin_00.jpg) · [开门](models/fxxkevo/preview/shot_doors.jpg) |
| [Ferrari FXX-K Evo · 金属冰蓝](models/fxxkice) | 0.4 | 纯模型 | [环视](models/fxxkice/preview/spin_00.jpg) · [开门](models/fxxkice/preview/shot_doors.jpg) |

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

[58 项增量资源](models/missionshq4/resources)及 [36 张环绕图与 6 张状态图](models/missionshq4/preview)由根目录清单索引。预览在 Apple Silicon Mac 上使用 Godot 3.2.2 桌面 GLES2 路径渲染，分辨率 960×600。离线场景临时替代了 15 项原厂依赖和两个隐藏气流节点，提交的模型保留原始依赖和节点。预览结果仅代表离线环境。

### 0.5 恢复原始几何

HQ 5 恢复 0.3 的 32 个原始网格。初始画面绘制 408,441 个三角形，四个车轮共用一份 18,164 面的网格。保留完整内饰、制动组件和顶点环境遮蔽（AO）。默认可见 43 个网格实例，开大灯或雾灯时可达 46 个。

## 五车的材质和下载

五款车均保留原始几何、材质分类、车漆配方和双面绘制。各车的环境图有四档镜面反射及一档漫反射，分别用独立的 512×512 DXT1 贴图。碳纤维纹理使用 128×128 DXT1。按每车轴距、轮距和接地点重新生成的阴影使用 1024×512 DXT5。七张贴图都有完整 mipmap，共 1,583,904 字节像素数据。

| 车型 | 初始绘制三角形 | 网格实例 | 增量资源 MB | 预览 MB |
| --- | ---: | ---: | ---: | ---: |
| Mission S HQ 5 | 408,441 | 43 | 5.64 | 2.31 |
| Huayra | 319,570 | 45 | 5.70 | 2.44 |
| G 63 | 276,680 | 48 | 5.22 | 2.50 |
| FXX-K Evo 赛车红 | 263,817 | 44 | 4.91 | 2.61 |
| FXX-K Evo 金属冰蓝 | 264,689 | 44 | 4.92 | 2.46 |

Huayra 和两款 FXX-K Evo 的前后轮尺寸不同。G 63 的轮胎尺寸相同，但各角网格与原始 AO 不同。四款车保留各轮原件，共用轮组场景和材质。支持[资源复用的管理器](https://github.com/qinxiaomiaomiaomiao-creator/MCU2-Model-Manager/commit/b9ee83be124298316c2116fad839a3126a7436e8)会核对同源已下载网格和贴图的大小与 SHA-256，跳过内容相同的文件。两款 FXX-K Evo 仅轮组就有 971,976 字节可复用。

五车的 [UV2 烘焙和独立预览](tools/mission_s/lod/README.md)在仓库外生成。2048 材质图单张占 16 MiB，部分细面仍需沿用原顶点数据。订阅版继续使用原始 AO。背面剔除留作后续实车性能对照。

## 检查和工具

```sh
python3 -m pip install zstandard==0.25.0
python3 tools/pack.py --check .
python3 -m unittest discover -s tests
python3 tools/audit.py --baseline .
python3 tools/audit.py --json . > /tmp/apviz-audit.json
```

严格模式按 [budgets.json](budgets.json) 逐项检查，超预算时返回非零。五车原始面数均超过暂定的 150,000 面，G 63 的 48 个可见实例也超过暂定的 45 个。CI 用 `--baseline` 锁定上述六项，阻止超出当前值的改动。计数只代表初始画面。所有尺寸按十进制 MB 计算，纹理数据以 GPU 支持对应压缩格式为前提。

[模型格式](docs/format.md) · [贴图生成和验证](tools/mission_s/README.md) · [原精度 UV2 烘焙](tools/mission_s/lod/README.md) · [P 挡实测记录和预算草案](docs/capabilities.md)

## 免责声明

- 本项目为个人非商业车迷自制 Mod，仅供学习与技术研究。
- 本项目与 Tesla, Inc.、Red Bull Racing、Scuderia Ferrari 及涂装中出现的任何品牌均无任何官方关联。
- 修改车机系统文件存在风险，操作前请充分理解步骤并自行承担相关后果。
