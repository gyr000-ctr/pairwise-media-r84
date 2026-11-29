"""killfeed 核心 API：去重、窗口合并、过期淘汰与容量上限（仅标准库）。

条目结构：(最后更新时间 t, killer, victim, 合并计数 count)。
内部用 OrderedDict 以“最近更新时间从旧到新”保存，键为 (killer, victim)：
  - 窗口内同一对再次出现 -> 合并计数并移到最新端；
  - entries() 反序输出 -> 时间倒序且稳定；
  - 过期只从最旧端弹出，剩余条目相对顺序不变；
  - 超过容量从最旧端淘汰。
"""

from collections import OrderedDict

# 窗口边界的浮点容差：年龄 <= window + EPS 仍视为在窗口内。
_EPS = 1e-12


class KillFeed:
    def __init__(self, window, cap):
        # 非法窗口 / 容量需可区分报错：类型错误 -> TypeError，取值错误 -> ValueError。
        if isinstance(window, bool) or not isinstance(window, (int, float)):
            raise TypeError("window 必须是 int 或 float")
        if window != window or window == float("inf") or window == float("-inf"):
            raise ValueError("window 必须是有限数值")
        if window <= 0:
            raise ValueError("window 必须为正数")
        if isinstance(cap, bool) or not isinstance(cap, int):
            raise TypeError("cap 必须是 int")
        if cap <= 0:
            raise ValueError("cap 必须为正整数")

        self._window = float(window)
        self._cap = cap
        self._now = None
        self._entries = OrderedDict()

    @staticmethod
    def _check_time(t):
        if isinstance(t, bool) or not isinstance(t, (int, float)):
            raise TypeError("t 必须是 int 或 float")
        if t != t or t == float("inf") or t == float("-inf"):
            raise ValueError("t 必须是有限数值")

    @staticmethod
    def _check_name(value, label):
        if not isinstance(value, str):
            raise TypeError(f"{label} 必须是 str")
        if not value:
            raise ValueError(f"{label} 不能为空字符串")

    def _advance(self, now):
        """推进逻辑时钟到 now，并从最旧端清除过期条目。"""
        if self._now is None or now > self._now:
            self._now = now
        cutoff = self._now - self._window - _EPS
        entries = self._entries
        while entries:
            key, entry = next(iter(entries.items()))
            if entry[0] > cutoff:
                break
            entries.popitem(last=False)

    def tick(self, t):
        """推进到绝对时间 t，移除此时已过期的条目。"""
        self._check_time(t)
        self._advance(t)

    def add(self, t, killer, victim):
        """记录一次击杀。

        窗口内同 (killer, victim) 合并为一条并累加计数，该条目刷新到最新
        位置；超过容量时淘汰最旧条目。返回受影响条目（单元素列表，O(1)）。
        """
        self._check_time(t)
        self._check_name(killer, "killer")
        self._check_name(victim, "victim")

        self._advance(t)

        key = (killer, victim)
        old = self._entries.get(key)
        count = 1 if old is None else old[3] + 1
        entry = (t, killer, victim, count)
        self._entries[key] = entry
        self._entries.move_to_end(key)

        if len(self._entries) > self._cap:
            self._entries.popitem(last=False)

        return [entry]

    def entries(self):
        """按时间倒序（同时间保持稳定次序）返回条目快照列表。"""
        return list(reversed(self._entries.values()))

    def count(self, killer, victim):
        """返回窗口内某 (killer, victim) 的合并计数，未知则为 0。"""
        entry = self._entries.get((killer, victim))
        return 0 if entry is None else entry[3]
