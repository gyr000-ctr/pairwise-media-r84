# scoreboard

## 题面（可直接粘贴）

计分板（并列跳号 + 增量有序结构）。约束：名次按并列跳号规则（同分取最小名次，例如 1,1,3）且与全量重排一致（≤1e-12）；增量更新用有序结构，单次更新复杂度不高于一次二分插入（操作计数可测）；同分按名字稳定；跨赛季快照合并后总分守恒（≤1e-12）；1 万条不超过 400 ms；非法分数与非法名字可区分报错。 工作目录为仓库内的 scoreboard/。 验收：cd scoreboard && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd scoreboard && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 实现说明

- `Scoreboard.update(name, delta)`：累加分数，返回新总分；`rank(name)` 取并列跳号
  名次（同分取最小名次，如 1,1,3）；`top(n)` 返回前 n 名名字列表（同分按名字字典序）。
- 有序结构：内部维护按 `(-score, name)` 排序的列表，每次更新做“二分定位旧键 +
  二分插入新键”，单次代价与一次 `bisect.insort` 同阶，不做全量重排。
- 浮点一致：每个玩家用 Shewchuk 精确展开（`math.fsum` 的逐次版本）累加，任意时刻
  总分等于全部历史增量无误差求和后的正确舍入，与全量重排逐位一致。
- 跨赛季合并：`Scoreboard.merge(*snapshots)` / `merge_snapshots(...)` 用 `math.fsum`
  汇总，同名玩家分数相加，总分守恒。
- 报错可区分：非法分数抛 `InvalidScoreError`，非法名字抛 `InvalidNameError`，二者都
  继承 `ScoreboardError(ValueError)`；查询不存在玩家抛 `UnknownPlayerError`
  （同时是 `KeyError`）。累加/合并溢出也按非法分数报错且不改变已有状态。
- 补充测试见 `tests/test_constraints.py`（并列跳号、与全量重排一致、操作计数、
  稳定排序、合并守恒、1 万条性能、错误可区分）。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
