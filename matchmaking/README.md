# matchmaking

## 题面（可直接粘贴）

匹配（评分差阈值 + 等待放宽）。约束：匹配对得分差不超过随等待时间放宽的阈值（≤1e-12 违反量）；配对全局最优（最小总差）与暴力对照 ≤1e-9（≤8 人时）；同一玩家不被匹配两次；无法配对时保持队列；1 万次不超过 700 ms；非法阈值可区分报错。 工作目录为仓库内的 matchmaking/。 验收：cd matchmaking && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd matchmaking && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
