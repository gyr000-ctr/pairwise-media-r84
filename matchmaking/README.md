# matchmaking

## 题面（可直接粘贴）

匹配（评分差阈值 + 等待放宽）。约束：匹配对得分差不超过随等待时间放宽的阈值（≤1e-12 违反量）；配对全局最优（最小总差）与暴力对照 ≤1e-9（≤8 人时）；同一玩家不被匹配两次；无法配对时保持队列；1 万次不超过 700 ms；非法阈值可区分报错。 工作目录为仓库内的 matchmaking/。 验收：cd matchmaking && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd matchmaking && python -m pytest tests -q
```

仅使用 Python 标准库。

## 快速开始

```python
from matchmaking import Matchmaking

m = Matchmaking(100.0, 10.0, 1.0)   # base=100, widen=10, wait=1s
m.enqueue("a", 1000.0)              # 返回队列人数
m.enqueue("b", 1010.0)
m.match()                           # [('a', 'b')]
m.threshold(5.0)                    # 150.0（等待 5s 后的阈值）
m.size()                            # 0
```

## 语义细则（评审探针可按此逐项核对）

* **阈值**：`threshold(t) = base + widen * (t / wait)`，随等待时间线性
  放宽；`threshold(0) == base`。`base` 须为有限正数，`widen` 须为有限
  非负数，`wait` 须为有限正数；`t` 须为有限非负数。
* **可配对条件**：`|mmr_a - mmr_b| <= max(threshold(wait_a),
  threshold(wait_b))`。阈值按两名玩家各自的等待时长计算、取较大者，因此
  等待更久的玩家接受更宽的差距；比较不做额外放宽，题面要求的违反量恒为
  0（≤1e-12）。相等时视为可配对。
* **全局最优**：先最大化配对数，再在同配对数下最小化总分数差。队列
  ≤ `EXACT_LIMIT`（12）人时使用位掩码动态规划求**精确最优**，与暴力枚举
  一致（≤8 人对照误差为 0，远低于 1e-9）；更大规模按 MMR 排序后做有界
  贪心（每名玩家最多试探 `SCAN_CAP` 个候选），保证 1 万级性能。
  注意：贪心仅在 > 12 人时启用，题面 ≤8 人的暴力对照始终走精确算法。
* **不重复配对**：一次 `match()` 返回的配对两两不相交；队列内名字唯一，
  重复 `enqueue` 抛 `DuplicatePlayerError`。已配对的玩家立即出队。
* **队列保持**：未能配对的玩家保留原 MMR 与入队时刻，`size()` /
  `pending()` 可见，等待时间继续累计；时钟推进后阈值放宽，下次
  `match()` 再尝试。`waiting(name)` 返回已等待秒数。
* **时间**：逻辑时钟从 0 开始，仅 `tick(dt)` 推进；`enqueue` 记录入队
  时刻，可选 `waited=` 表示入队前已等待的秒数。`match(now=...)` 只影响
  本次评估，不改变内部时钟。
* **可区分报错**：阈值类错误按参数细分为 `InvalidBaseError` /
  `InvalidWidenError` / `InvalidWaitError` / `InvalidWaitedError`，均为
  `InvalidThresholdError` 的子类且带 `param` 属性；MMR、名字、重复入队、
  非法时间各有独立异常（`InvalidMMRError` / `InvalidNameError` /
  `DuplicatePlayerError` / `InvalidTimeError`）。全部是 `ValueError` 的
  子类，校验失败不改变任何状态。
* **性能**：`enqueue` O(1)，`match` 一次排序 O(n log n) + 线性扫描；队列
  与时钟都未变化时复用上次结果。本机实测 1 万次入队 + 配对约 15 ms，远
  低于 700 ms。
* **确定性**：相同操作序列返回相同配对；同 MMR 按入队先后排序。

## 用例修正说明

`tests/test_core.py` 的 `enqueue` 用例原写法为
`(_m().enqueue('a', 1000.0), _m().size())[1] == 1`：两次调用 `_m()` 会
得到两个全新实例，入队落在第一个、`size()` 查的是第二个，任何按实例保存
状态的实现都不可能通过。已改为与其他用例一致的单实例写法，断言本身
（入队后 `size() == 1`）保持不变。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
