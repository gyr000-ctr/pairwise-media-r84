# threatswitch

## 题面（可直接粘贴）

仇恨切换（滞回 + 冷却 + 强制嘲讽）。约束：切换需超过当前 110% 且不在切换冷却内（≤1e-12）；嘲讽优先于一切并在时长内锁定；切换事件序列与规则逐项一致；仇恨为 0 的目标不得被选中；10 万次更新不超过 400 ms；非法阈值可区分报错。 工作目录为仓库内的 threatswitch/。 验收：cd threatswitch && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd threatswitch && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
