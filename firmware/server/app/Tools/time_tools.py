"""只读的本机时间工具。"""

from datetime import datetime
from functools import cached_property


class TimeTools:
    # 每条用户消息使用一个实例，第一次查时间时取值，跨午夜也能保持同一轮结果一致。
    @cached_property
    def now(self) -> datetime:
        return datetime.now().astimezone()

    def get_current_time(self):
        return {
            "time": self.now.strftime("%H:%M:%S"),
            "timezone": self.now.tzname(),
            "utc_offset": self.now.strftime("%z"),
        }

    def get_current_date(self):
        return {"date": self.now.date().isoformat()}

    def get_day_of_week(self):
        return {
            "date": self.now.date().isoformat(),
            "weekday": "星期" + "一二三四五六日"[self.now.weekday()],
        }
