"""When the first reply and follow-ups go out (house_rules 1). Pure functions of the arrival time."""
from datetime import datetime, time, timedelta


def _hhmm(text):
    """Turn "08:00" into a time."""
    h, m = text.split(":")
    return time(int(h), int(m))


def reply_time(received, cfg):
    """When the first reply goes out.

    Takes: the arrival time and the `reply:` config (delay, window, night send time).
    Returns: arrival + delay inside 08:00-21:00. Before 08:00 -> 08:00 the same day;
             21:00 or later -> 08:00 the next morning. Never after 20:59.
    """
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
    """When the follow-ups go out.

    Takes: the first reply's time and the `followups:` config.
    Returns: one datetime per day in days_after_reply (day +3 and +7), at send_at (10:00).
    """
    at = _hhmm(cfg["send_at"])
    return [datetime.combine(reply_at.date() + timedelta(days=d), at, reply_at.tzinfo)
            for d in cfg["days_after_reply"]]
