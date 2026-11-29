"""When the first reply and follow-ups go out (house_rules 1). Pure functions of the arrival time."""
from datetime import datetime, time, timedelta


def _hhmm(text):
    h, m = text.split(":")
    return time(int(h), int(m))


def reply_time(received, cfg):
    """Arrival + delay, inside the sending window. Night arrivals go out the next morning."""
    start, end = _hhmm(cfg["window_start"]), _hhmm(cfg["window_end"])
    night = _hhmm(cfg["night_send_at"])
    t = received.timetz().replace(tzinfo=None)
    if t < start:                                           # before 08:00 -> this morning
        return datetime.combine(received.date(), night, received.tzinfo)
    if t >= end:                                            # 21:00 or later -> next morning
        return datetime.combine(received.date() + timedelta(days=1), night, received.tzinfo)
    send = received + timedelta(minutes=cfg["delay_minutes"])
    last = datetime.combine(received.date(), end, received.tzinfo) - timedelta(minutes=1)
    return min(send, last)                                  # 20:58 arrival -> 20:59, never 21:03


def followup_times(reply_at, cfg):
    at = _hhmm(cfg["send_at"])
    return [datetime.combine(reply_at.date() + timedelta(days=d), at, reply_at.tzinfo)
            for d in cfg["days_after_reply"]]
