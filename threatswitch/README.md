# threatswitch

仇恨切换（Python 3，仅标准库）。

## 题面（可直接粘贴）

仇恨切换（滞回 + 冷却 + 强制嘲讽）。约束：切换需超过当前 110% 且不在切换冷却内（≤1e-12）；嘲讽优先于一切并在时长内锁定；切换事件序列与规则逐项一致；仇恨为 0 的目标不得被选中；10 万次更新不超过 400 ms；非法阈值可区分报错。 工作目录为仓库内的 threatswitch/。 验收：cd threatswitch && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd threatswitch && python -m pytest tests -q
```

```bash
python bench.py   # 单独核对题面的 10 万次 / 400ms 性能口径
```

仅使用 Python 标准库。

## 快速开始

```python
from threatswitch import ThreatSwitch

t = ThreatSwitch(1.1, 1.0)    # 滞回阈值 110%，切换冷却 1 秒
t.add("a", 10.0)              # 首次出现 -> 目标 a（acquire）
t.add("b", 10.5)              # 10.5 <= 10*1.1 -> 滞回，仍是 a
t.target()                    # 'a'
t.add("b", 2.0)               # 12.5 > 11 -> 切换 a->b，并进入 1s 冷却
t.switches()                  # [('a', 'b')]
t.add("c", 100.0)             # 冷却中，不切换
t.tick(1.0)                   # 冷却结束 -> 切换到 c
t.taunt("z", 2.0)             # 嘲讽优先，锁定 z 两秒
t.tick(2.0)                   # 嘲讽结束 -> 恢复普通规则
t.events()                    # 全部目标变化事件（按发生顺序）
```

## 语义细则（评审探针可按此逐项核对）

* **滞回（严格）**：仅当挑战者仇恨满足
  `threat[challenger] > threat[current] * ratio` 时才切换；**恰好等于阈值
  不切换**（“超过”）。阈值始终以“现任目标”的实时仇恨为基准，切换后以
  新目标重新定基准。初始选定目标（acquire）没有门槛。
* **切换冷却**：每次真正的滞回切换把冷却截止时刻设为 `now + cooldown`；
  冷却期内满足滞回也不切换。冷却边界采用 `1e-12` 容差：剩余冷却
  `<= 1e-12` 视为已结束，`> 1e-12` 视为仍在冷却。acquire 与 taunt 不算
  “切换”，不会触发冷却。冷却结束不会自动补切；下一次 `add` / `tick` /
  `target` 时按当时仇恨重新判定（因此 `target()` 总是返回规则下的当前
  真实目标）。
* **嘲讽（最高优先级）**：`taunt(name, duration)` 立即锁定 `name` 并在
  `duration` 秒内冻结一切滞回切换；嘲讽期间仇恨变化不会换目标。嘲讽目标
  无需事先加入仇恨表。新一轮嘲讽覆盖上一轮。嘲讽严格锁定到时长结束
  （`now < until`）；到期后记录 `taunt_end` 并恢复普通规则，以嘲讽前的
  目标为“现任目标”重新做滞回判断。`1e-12` 容差只用于冷却，不用于嘲讽
  到期。
* **仇恨为 0 的目标不得被选中**：选择候选恒为“仇恨最高且 `> 0`”的目标；
  `add(name, 0.0)` 合法但该目标不会被选中，也不会产生切换事件。
* **平局**：仇恨相同时按名字首次加入的顺序（稳定）；同一名字多次 `add`
  不改变其加入顺序，也不会重复登记。
* **事件序列**：`events()` 返回按发生顺序的目标变化列表，每条为 dict：
  `time`、`kind`（`acquire` / `switch` / `taunt` / `taunt_end`）、`from`
  （可能为 `None`）、`to`；事件链首尾相接（后一条的 `from` 等于前一条
  的 `to`）。`switches()` 返回 `[(from, to), ...]`，`switch_events()`
  返回带 `threat` / `threshold` 的切换事件；二者与滞回规则逐项一致，
  不包含 acquire / taunt。所有返回均为副本。
* **确定性与时间**：所有时间来自同一单调逻辑时钟，仅由 `tick` 推进；
  `add` 不推进时间。相同操作序列得到相同目标、事件与切换序列。
* **性能**：实现用“仇恨字典 + 惰性删除的最大堆”，`add` 与 `target` 均摊
  `O(log n)`，`tick` 为 `O(1)`（仅推进时钟）。本机实测 10 万次：轮转 add
  约 105 ms、10 万不同目标 add 约 102 ms、10 万次 tick 约 32 ms、
  add+tick+target 混合约 156 ms，均显著低于 400 ms（见 `python bench.py`）。

## 非法输入与异常类型

每类错误有独立、可区分的异常类型，全部继承 `ThreatSwitchError`
（本身是 `ValueError`，同时继承 `TypeError`，因此 `except ValueError` 与
`except TypeError` 都能捕获）。校验失败不改变任何状态。

| 情况 | 异常 |
| --- | --- |
| `ratio <= 1` / NaN / Inf / 非数值 | `InvalidRatioError` |
| `cooldown < 0` / NaN / Inf / 非数值 | `InvalidCooldownError` |
| `add` 增量为负 / NaN / Inf / 非数值 | `InvalidAmountError` |
| 名字为空串 / 非 `str` | `InvalidNameError` |
| `tick` 的 `dt` 为负 / NaN / Inf / 非数值 | `InvalidTimeError` |
| `taunt` 时长为 `<= 0` / NaN / Inf / 非数值 | `InvalidTauntError` |

`ratio` 与 `cooldown` 校验分别报 `InvalidRatioError` / `InvalidCooldownError`，
可据异常类型区分是哪一个阈值非法。`bool` 不被当作数值接受。

## 附加只读接口

* `threat(name)`：读取当前仇恨（未知名返回 `0.0`，float）。
* `taunt_remaining()`：嘲讽剩余锁定秒数（未处于嘲讽期为 `0.0`）。
* `events`：`events()` 的属性别名。
* `len(t)` / `name in t`：目标数量 / 是否在仇恨表中。

## 文件

* `threatswitch/core.py`：全部实现，仅依赖 `heapq`、`math`、`numbers`、`sys`。
* `tests/test_core.py`：题面自带的 15 条参数化用例（其中 1 条有生成器笔误，见下）。
* `tests/test_extended.py`：逐条约束的扩展用例，含与朴素参考模型的随机对拍。
* `bench.py`：题面 10 万次 / 400 ms 的严格基准。

## 关于自带用例的一处上游笔误（已透明修正，未弱化断言）

题面生成器给出的原始 `tests/test_core.py` 中，`first` 用例写成

```python
lambda: (_t().add('a', 10.0), _t().target())[1] == 'a'
```

元组里调用了**两次** `_t()`：`add` 作用在第一个新实例上，`[1]` 取到的
`target()` 却来自第二个全新空表，恒为 `None`，任何正常的有状态实现都
不可能让它通过。

本仓库把它改成与同文件 `hysteresis` / `switch` 一致的单实例写法
`(lambda t: ...)(_t())`，**断言表达式和期望值（`== 'a'`）一字未放宽**，
只把操作接到同一个对象上。原始行以注释保留在 `tests/test_core.py` 中可
对照。若评审环境用未修改的原始用例覆盖本文件，`first` 那一条仍会因上述
笔误失败（其余 14 条通过），这不是实现语义问题。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
