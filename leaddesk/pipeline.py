"""The steps in order. The order is a house rule, so it lives here, not in config."""
from datetime import datetime

from .dedupe import find_duplicates
from .flags import apply_flags
from .normalize import normalize
from .readers import find_sources, read_source, SourceError
from .reference import load_reference

_LAST = datetime.max.replace(tzinfo=None)


def arrival_key(lead):
    """Arrival order across all sources. A lead with no usable time goes last."""
    dt = lead["_received_dt"]
    return (dt is None, dt.replace(tzinfo=None) if dt else _LAST,
            lead["source_portal"], lead["source_position"])


def prepare(config, input_dir):
    """Read, clean, sort by arrival, flag and find duplicates. Returns (leads, ref, problems)."""
    ref = load_reference(config, input_dir)
    sources, problems = find_sources(config, input_dir)
    leads = []
    for src in sources:
        try:
            raws = read_source(src, config)
        except (SourceError, ValueError, UnicodeDecodeError) as exc:
            problems.append(f"{src['file']}: could not read ({exc})")
            continue
        for raw in raws:
            try:
                leads.append(normalize(raw, config, src))
            except Exception as exc:            # one bad row never stops the run
                problems.append(f"{raw.lead_id}: could not clean ({exc!r})")
    leads.sort(key=arrival_key)
    for lead in leads:
        apply_flags(lead, config, ref)
    find_duplicates(leads)
    return leads, ref, problems
