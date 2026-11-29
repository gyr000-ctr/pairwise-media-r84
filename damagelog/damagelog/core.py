"""damagelog 核心 API（仅标准库）。

提供伤害日志的时间窗聚合与按来源分段统计：

- 日志写入固定容量的环形缓冲，溢出时淘汰最旧记录；
- ``bucket`` 按时间窗对时间戳分桶；
- ``summary`` 在同时间窗/缓冲内按来源分组求和，使用 ``math.fsum``
  保证聚合结果与输入顺序无关，且分组求和总量守恒。
"""

import math

__all__ = [
    "DamageLog",
    "DamageLogError",
    "InvalidWindowError",
    "InvalidCapError",
    "InvalidAmountError",
    "InvalidTimeError",
]


class DamageLogError(ValueError):
    """所有 damagelog 参数错误的基类（同时是 ValueError）。"""


class InvalidWindowError(DamageLogError):
    """非法时间窗（非正数、NaN、非数值类型）。"""


class InvalidCapError(DamageLogError):
    """非法环形缓冲容量（非正整数）。"""


class InvalidAmountError(DamageLogError):
    """非法伤害数值（负数、NaN/Inf、非数值类型）。"""


class InvalidTimeError(DamageLogError):
    """非法时间戳（NaN/Inf、非数值类型）。"""


def _is_real_number(value):
    """是否为有限实数（显式排除 bool，bool 不作为数值接受）。"""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


class DamageLog:
    """定容环形伤害日志，支持时间窗分桶与按来源聚合。

    Parameters
    ----------
    window:
        时间窗宽度，必须为正的有限实数。
    cap:
        环形缓冲容量，必须为正整数；缓冲满后新记录淘汰最旧记录。
    """

    def __init__(self, window, cap):
        if not _is_real_number(window) or window <= 0:
            raise InvalidWindowError(
                "window must be a positive finite real number, got %r" % (window,)
            )
        if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
            raise InvalidCapError(
                "cap must be a positive integer, got %r" % (cap,)
            )

        self._window = float(window)
        self._cap = cap
        # 定长环形缓冲：槽位为 None 或 (bucket_index, src, amount)
        self._slots = [None] * cap
        self._head = 0  # 下一个写入位置（即最旧记录所在位置）
        self._size = 0

    @property
    def window(self):
        return self._window

    @property
    def cap(self):
        return self._cap

    def add(self, t, src, amount):
        """记录一条伤害日志；缓冲满时淘汰最旧记录。返回 None。"""
        if not _is_real_number(t):
            raise InvalidTimeError(
                "t must be a finite real number, got %r" % (t,)
            )
        if not _is_real_number(amount) or amount < 0:
            raise InvalidAmountError(
                "amount must be a non-negative finite real number, got %r"
                % (amount,)
            )

        b = math.floor(t / self._window)
        self._slots[self._head] = (b, src, float(amount))
        self._head = (self._head + 1) % self._cap
        if self._size < self._cap:
            self._size += 1
        return None

    def bucket(self, t):
        """返回时间戳 ``t`` 所属时间窗的整数索引（floor 分桶）。"""
        if not _is_real_number(t):
            raise InvalidTimeError(
                "t must be a finite real number, got %r" % (t,)
            )
        return math.floor(t / self._window)

    def size(self):
        """当前缓冲内保留的日志条数（0 <= size <= cap）。"""
        return self._size

    def summary(self):
        """按来源分组求和。

        返回 ``{src: total_amount}`` 的新字典。使用 ``math.fsum``
        求和，结果与日志插入顺序无关；各来源之和等于缓冲内全部
        伤害量（总量守恒，误差仅来自最终一次浮点舍入）。
        """
        groups = {}
        slots = self._slots
        for record in slots:
            if record is None:
                continue
            _, src, amount = record
            bucket_list = groups.get(src)
            if bucket_list is None:
                groups[src] = [amount]
            else:
                bucket_list.append(amount)
        return {src: math.fsum(values) for src, values in groups.items()}
