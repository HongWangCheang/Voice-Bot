"""按运行服务器的本地日历解析提醒时间。"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, time, timedelta


@dataclass(frozen=True)
class Schedule:
    trigger_at: int
    repeat_type: str


WEEKDAYS = "一二三四五六日"
DAYS = {"今天": 0, "明天": 1, "后天": 2, "大后天": 3}
NUMBER = r"[0-9〇零一二两三四五六七八九十]"
DATE_TOKEN = (
    r"(?:大后天|今天|明天|后天|每天|每日|[今明后每][早晚]上?|"
    r"(?:每个?|本|这|下下?)?(?:周|星期|礼拜)[一二三四五六日天1-7]|"
    rf"(?:{NUMBER}{{4}}年)?{NUMBER}{{1,3}}月{NUMBER}{{1,3}}[日号]|\d{{4}}-\d{{1,2}}-\d{{1,2}})"
)
PERIOD = r"(?:凌晨|早晨|早上|上午|中午|下午|傍晚|晚上|夜里)"
DIGITS = str.maketrans("〇零一二两三四五六七八九", "001223456789")
ASK_TIME = "请告诉我具体的日期和时间，比如明天下午三点。"
ASK_CLOCK = "请说明是上午还是下午，或者用二十四小时制，比如十八点。"


def _numbers(text):
    text = text.translate(DIGITS)
    return re.sub(
        r"(\d?)十(\d?)",
        lambda m: str(int(m[1] or 1) * 10 + int(m[2] or 0)),
        text,
    )


def _clock(text):
    match = re.fullmatch(
        rf"({PERIOD})?(\d{{1,2}})"
        r"(?::(\d{2})(?::(\d{2}))?|[点时](?:钟|整|(半|1刻|3刻)|(\d{1,2})分?)?)",
        _numbers(text),
    )
    if not match:
        raise ValueError(ASK_TIME)

    period, hour, minute, second, fraction, spoken_minute = match.groups()
    hour = int(hour)
    if not period and minute is None and 1 <= hour <= 12:
        raise ValueError(ASK_CLOCK)
    if fraction:
        minute = {"半": 30, "1刻": 15, "3刻": 45}[fraction]
    if period in ("下午", "傍晚", "晚上", "夜里"):
        if hour == 0 or (hour == 12 and period != "下午"):
            raise ValueError("请用二十四小时制说明日期和时间，比如明天零点。")
        if hour < 12:
            hour += 12
    elif period == "中午":
        if hour in (1, 2):
            hour += 12
        if not 11 <= hour <= 14:
            raise ValueError(ASK_CLOCK)
    elif period == "凌晨" and hour == 12:
        hour = 0
    elif period and hour >= 12:
        raise ValueError(ASK_CLOCK)
    try:
        return time(hour, int(minute or spoken_minute or 0), int(second or 0))
    except ValueError:
        raise ValueError("这个时间无效，请再说一遍具体几点几分。") from None


def _delay(text):
    text = _numbers(text)
    half = re.fullmatch(r"(?:(\d+)个?)?半个?小时(?:之|以)?后", text)
    if half:
        text = f"{half[1] or 0}小时30分钟后"
    match = re.fullmatch(
        r"(?:(\d+)个?小时)?(?:(\d+)分钟?)?(?:(\d+)秒钟?)?(?:之|以)?后", text
    )
    if not match:
        return None
    hours, minutes, seconds = (int(value or 0) for value in match.groups())
    delay = hours * 3600 + minutes * 60 + seconds
    if not delay:
        raise ValueError("倒计时需要多长时间？")
    return delay


def parse_schedule(when: str, now: datetime, previous: Schedule | None = None) -> Schedule:
    text = unicodedata.normalize("NFKC", when).strip(" \t\n，,。.!！")
    if not text or len(text) > 80:
        raise ValueError(ASK_TIME)
    # 先保留日期与时刻的分界，再去掉语音转写可能插在数字之间的空格。
    text = re.sub(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:\s+|T)", r"\1年\2月\3日", text)
    text = re.sub(r"\s+", "", text)
    text = text.replace("星期", "周").replace("礼拜", "周").replace("每个周", "每周")
    text = re.sub(r"^([今明后每])(早|晚)上?", r"\1天\2上", text)
    delay = _delay(text)
    if delay is not None:
        stamp = int(now.timestamp()) + delay
        try:
            datetime.fromtimestamp(stamp)
        except (ValueError, OverflowError, OSError):
            raise ValueError("倒计时时长超出了日历范围。") from None
        return Schedule(stamp, "once")

    day = now.date()
    repeat = "once"
    weekday = re.match(r"(每|本|这|下下|下)?周([一二三四五六日天1-7])", text)
    relative = re.match(r"今天|明天|大后天|后天|每天|每日", text)
    calendar = re.match(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})[日号]", _numbers(text))
    if weekday:
        prefix, name = weekday.groups()
        index = WEEKDAYS.index(name.replace("天", "日")) if not name.isdigit() else int(name) - 1
        offset = index - day.weekday()
        if prefix in (None, "每"):
            offset %= 7
        day += timedelta(days=offset + {"下": 7, "下下": 14}.get(prefix, 0))
        if prefix == "每" or (prefix is None and previous and previous.repeat_type == "weekly"):
            repeat = "weekly"
        text = text[weekday.end():]
    elif relative:
        label = relative[0]
        if label in DAYS:
            day += timedelta(days=DAYS[label])
        else:
            repeat = "daily"
        text = text[relative.end():]
    elif calendar:
        year, month, number = calendar.groups()
        try:
            day = day.replace(year=int(year or day.year), month=int(month), day=int(number))
        except ValueError:
            raise ValueError("这个日期不存在，请再说一遍年月日。") from None
        text = calendar.string[calendar.end():]
    elif previous:
        day = datetime.fromtimestamp(previous.trigger_at).date()
        repeat = previous.repeat_type

    if not text:
        if previous is None:
            raise ValueError("具体几点提醒你？请说明时段，比如下午三点。")
        clock = datetime.fromtimestamp(previous.trigger_at).time()
    else:
        clock = _clock(text)
    target = datetime.combine(day, clock)
    if weekday and not weekday[1] and target <= now:
        target += timedelta(days=7)
    stamp = int(target.timestamp())
    if stamp <= now.timestamp() and repeat == "once":
        raise ValueError("这个时间已经过去了，请指定一个未来的时间。")
    if datetime.fromtimestamp(stamp) != target:
        raise ValueError("本地时钟在这一天会跳过这个时刻，请换个时间。")
    schedule = Schedule(stamp, repeat)
    if repeat != "once" and stamp <= now.timestamp():
        return next_occurrence(schedule, int(now.timestamp()))
    return schedule


def next_occurrence(schedule: Schedule, after: int) -> Schedule | None:
    if schedule.repeat_type == "once":
        return None
    step = {"daily": 1, "weekly": 7}[schedule.repeat_type]
    start = datetime.fromtimestamp(schedule.trigger_at)
    # 直接跳到当前周期，再按日历递增，避免夏令时切换导致时刻漂移。
    elapsed = (datetime.fromtimestamp(after).date() - start.date()).days
    target = start + timedelta(days=max(elapsed, 0) // step * step)
    while True:
        stamp = int(target.timestamp())
        if stamp > after and datetime.fromtimestamp(stamp) == target:
            return Schedule(stamp, schedule.repeat_type)
        target += timedelta(days=step)


def describe_schedule(schedule: Schedule) -> str:
    local = datetime.fromtimestamp(schedule.trigger_at)
    if schedule.repeat_type == "weekly":
        label = "每周" + WEEKDAYS[local.weekday()]
    elif schedule.repeat_type == "daily":
        label = "每天"
    else:
        label = f"{local.year}年{local.month}月{local.day}日"
    return label + " " + local.strftime("%H:%M:%S" if local.second else "%H:%M")
