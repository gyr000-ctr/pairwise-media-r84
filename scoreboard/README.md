# scoreboard

## 题面（可直接粘贴）

计分板（并列跳号 + 增量有序结构）。约束：名次按并列跳号规则（同分取最小名次，例如 1,1,3）且与全量重排一致（≤1e-12）；增量更新用有序结构，单次更新复杂度不高于一次二分插入（操作计数可测）；同分按名字稳定；跨赛季快照合并后总分守恒（≤1e-12）；1 万条不超过 400 ms；非法分数与非法名字可区分报错。 工作目录为仓库内的 scoreboard/。 验收：cd scoreboard && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd scoreboard && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
