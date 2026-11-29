"""scoreboard 核心 API（初始未实现，仅标准库）。"""


class Scoreboard:
    def update(self, name, delta):
        """更新"""
        raise NotImplementedError

    def rank(self, name):
        """名次"""
        raise NotImplementedError

    def top(self, n):
        """前 n 名"""
        raise NotImplementedError
