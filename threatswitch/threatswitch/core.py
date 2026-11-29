"""threatswitch 核心 API（初始未实现，仅标准库）。"""


class ThreatSwitch:
    def __init__(self, ratio, cooldown):
        """构造"""
        raise NotImplementedError

    def add(self, name, v):
        """加仇恨"""
        raise NotImplementedError

    def tick(self, dt):
        """推进"""
        raise NotImplementedError

    def target(self):
        """当前目标"""
        raise NotImplementedError
