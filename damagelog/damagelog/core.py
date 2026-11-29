"""damagelog 核心 API（初始未实现，仅标准库）。"""


class DamageLog:
    def __init__(self, window, cap):
        """构造"""
        raise NotImplementedError

    def add(self, t, src, amount):
        """记录"""
        raise NotImplementedError

    def bucket(self, t):
        """时间窗"""
        raise NotImplementedError

    def summary(self):
        """汇总"""
        raise NotImplementedError
