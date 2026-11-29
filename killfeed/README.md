# killfeed

## 题面（可直接粘贴）

击杀播报（去重 + 合并 + 过期）。约束：同（击杀者, 受害者）在窗口内合并计数（≤1e-12）；列表按时间倒序且稳定；过期条目移除后剩余顺序不变；容量上限淘汰最旧；10 万条不超过 300 ms；非法窗口可区分报错。 工作目录为仓库内的 killfeed/。 验收：cd killfeed && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd killfeed && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
