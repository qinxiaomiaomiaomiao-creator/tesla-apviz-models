# P 挡性能记录

`tools/capabilities.py` 在电脑上生成和校验本地记录。它从 [audit.py](../tools/audit.py) 读取几何和贴图统计，不连接车辆，不读取原厂包，不安装模型。未测字段保持 `null`。日志、照片和记录请保存在仓库外。

## 生成空表

从当前车型库根目录执行。依赖与 `audit.py` 相同。

```sh
records=$(mktemp -d)
python3 tools/capabilities.py . --output "$records/capabilities.json"
echo "$records"
```

如另有原版 F1 的本地仓库，可在生成及复核时加 `--f1-repo <原版目录>`。

| 对照组 | 用途 |
| --- | --- |
| `factory` | 同一辆车、同一固件的原厂车型基准 |
| `missionshq4`、`fxxkevo` | 优先记录 HQ 5 与赛车红的原始表现 |
| `g63`、`huayra`、`fxxkice` | 对比不同轮组与车身的开销 |
| `rb22`、`sf26` | 可选的低面数对照。原版有封装贴图，本工具只统计几何 |
| `missionshq4-simple` | 与同版 Mission S 比较，只更换车漆着色器 |
| `missionshq4-cull` | 与同版 Mission S 比较，只打开背面剔除，另检查车身是否出现缺口 |

要准备最后两组独立的本地测试资源，在仓库根目录执行 `python3 tools/mission_s/probe.py --output /tmp/mission-probes .`。两个变体沿用源车的静态网格计数和资源摘要。剔除效果需要实际观察，不能用三角面数折半代替。

## 每个车型记录至少 60 秒

1. 每次使用同一辆车、同一固件、同一渲染器和同一视角。先记录原厂车型。在 `session` 填写 `firmware`、`renderer`、`view`，注明昼夜、灯态、分辨率及冷启动或热启动。知道原厂包 SHA-256 时可填 `base_sha256`，未知留空。
2. 车辆保持静止且处于 P 挡。在各组的 `run` 里填写实际的 `gear`、`seconds`、渲染器日志中的平均帧率 `mean_fps`、从加载开始至首帧显示的毫秒数 `first_frame_ms`。把报错逐条填入 `errors`，确认无报错填 `[]`。启动失败时记录错误，将缺失的测量值留为 `null`。
3. 在 `log` 记录本地日志文件名或位置，`photo` 可填写屏幕照片路径。未测的整组 `run` 保持原样。更换固件、资源或视角要另建记录。

```sh
python3 tools/capabilities.py . --records "$records/capabilities.json" --output "$records/review.json"
```

工具复核字段、时长、档位、版本和源文件摘要，重算静态数据。日志和照片内容由记录人核对。`difference` 为本组减基准，帧率为正表示更快，首帧时间为负表示更快。缺少任一组或出现错误时不计算差值。不同车型同时改变了几何、材质和视野覆盖率，不能单凭帧率差判断瓶颈。

## 可选的预算草案

只有在原厂和目标车型均有完整、无报错的实测记录，且人工确认余量后，才填写 `budget_guidance`。以 `drawn_triangles`、`visible_instances` 或 `texture_bytes` 为键，每个值是一个对象，包含完整车型的 `probe` 编号、选定的正整数上限 `limit` 及判断依据 `reason`。上限不能高于作为依据的实测车型静态负载。两个单项测试变体不作为预算依据。

```sh
python3 tools/capabilities.py . --records "$records/capabilities.json" \
  --output "$records/checked.json" --propose-budgets "$records/budgets.json"
diff -u budgets.json "$records/budgets.json"
```

只有明确指定的指标会改动。其余预算和例外保持不变，需一并人工复核。工具只创建仓库外的新文件，不会覆盖原记录、更新车型清单或自动发布预算。
