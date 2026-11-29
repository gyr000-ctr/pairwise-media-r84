"""killfeed 核心 API（初始未实现，仅标准库）。"""


class KillFeed:
    def __init__(self, window, cap):
        """构造"""
        raise NotImplementedError

    def add(self, t, killer, victim):
        """记录"""
        raise NotImplementedError

    def entries(self):
        """条目"""
        raise NotImplementedError

    def count(self, killer, victim):
        """计数"""
        raise NotImplementedError
