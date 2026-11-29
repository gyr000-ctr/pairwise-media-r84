"""matchmaking 核心 API（初始未实现，仅标准库）。"""


class Matchmaking:
    def __init__(self, base, widen, wait):
        """构造"""
        raise NotImplementedError

    def enqueue(self, name, mmr):
        """入队"""
        raise NotImplementedError

    def match(self):
        """配对"""
        raise NotImplementedError

    def threshold(self, waited):
        """阈值"""
        raise NotImplementedError
