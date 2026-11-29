# damagelog

## 题面（可直接粘贴）

伤害日志聚合（时间窗 + 分段统计）。约束：日志按时间窗聚合并与解析式 ≤1e-9；同窗内按来源分组求和且总量守恒（≤1e-12）；环形缓冲长度可配且溢出淘汰最旧；聚合顺序无关；10 万条不超过 400 ms；非法窗口可区分报错。 工作目录为仓库内的 damagelog/。 验收：cd damagelog && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd damagelog && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
