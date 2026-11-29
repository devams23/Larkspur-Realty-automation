"""Readers: turn any lead file into a list of RawLead records.

Two separate jobs, on purpose:
  1. FORMAT  - split the file into records, each a flat {column: value} dict.
               Knows CSV (any delimiter), JSON, JSONL and text blocks. Knows nothing about leads.
  2. MEANING - rename each column to one of our field names using the synonyms in config.yaml.

So a new source in a known format needs no code: only, at most, a line in config.yaml.
Nothing here cleans values (that is normalize.py) or decides anything about a lead.
"""
import csv
import email.utils
import io
import json
import re
import string
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RawLead:
    lead_id: str          # "<letter>:<id>", e.g. "A:NF-1001" or "B:r1"
    source: str           # the source letter
    file: str
    position: int         # 1-based position of the record in its file
    fields: dict          # our field name -> raw value, e.g. {"phone": "98765 00113"}
    unmapped: dict = field(default_factory=dict)   # columns we could not name: kept, not dropped
    raw: dict = field(default_factory=dict)        # the record exactly as read, for traceability


class SourceError(Exception):
    """A whole file could not be read. The run logs it and carries on with the other files."""


# ---------------------------------------------------------------- 1. FORMAT

def read_records(path, separator_pattern):
    """Return [(record_id_or_None, {column: value}), ...] for any supported format."""
    text = Path(path).read_text(encoding="utf-8-sig")
    if not text.strip():
        return []
    suffix = Path(path).suffix.lower()

    if suffix == ".jsonl":
        return [(None, _flatten(json.loads(line))) for line in text.splitlines() if line.strip()]
    if suffix == ".json":
        return [(None, _flatten(item)) for item in _first_list_of_dicts(json.loads(text))]
    if re.search(separator_pattern, text, re.MULTILINE):
        return _read_text_blocks(text, separator_pattern)
    if suffix in (".csv", ".tsv", ".txt"):
        return [(None, row) for row in _read_csv(text)]
    raise SourceError(f"unsupported file format: {Path(path).name}")


def _read_csv(text):
    sample = text[:4096]
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        # Fall back to whichever candidate appears most in the header line.
        header = sample.splitlines()[0]
        delimiter = max(",;\t|", key=header.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    rows = []
    for row in reader:
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue  # skip fully blank lines
        extra = row.pop(None, None)  # cells beyond the header: a sign of a shifted row
        if extra:
            row["_extra_cells"] = " | ".join(extra)
        rows.append({k: (v if v is not None else "") for k, v in row.items()})
    return rows


def _read_text_blocks(text, separator_pattern):
    """Email-like blocks: a separator line with an id, 'Key: value' headers, a blank line, a body."""
    records = []
    parts = re.split(separator_pattern, text, flags=re.MULTILINE)
    # re.split with one group gives: [before, id1, block1, id2, block2, ...]
    for block_id, block in zip(parts[1::2], parts[2::2]):
        lines = block.strip("\n").splitlines()
        headers, body_start = {}, len(lines)
        for i, line in enumerate(lines):
            if not line.strip():
                body_start = i + 1
                break
            key, sep, value = line.partition(":")
            if not sep:
                body_start = i
                break
            headers[key.strip()] = value.strip()
        record = dict(headers)
        if "From" in headers:
            name, addr = email.utils.parseaddr(headers["From"])
            record["from.name"] = name
            record["from.email"] = addr
            del record["From"]
        record["body"] = "\n".join(lines[body_start:]).strip()
        records.append((block_id, record))
    return records


def _flatten(obj, prefix=""):
    """{"contact": {"phone": "1"}} -> {"contact.phone": "1"}. Lists stay lists."""
    out = {}
    for key, value in obj.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten(value, name + "."))
        else:
            out[name] = value
    return out


def _first_list_of_dicts(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and all(isinstance(v, dict) for v in value):
                return value
    raise SourceError("JSON file has no list of records")


# ---------------------------------------------------------------- 2. MEANING

_PUNCT = re.compile(r"[^\w.]+")


def header_key(header):
    """'Budget (Lakh)' -> 'budget lakh', 'E-mail' -> 'e mail', 'contact.phone' stays."""
    return _PUNCT.sub(" ", str(header).replace("_", " ")).strip().lower()


def build_synonym_map(fields_config):
    return {header_key(s): name for name, synonyms in fields_config.items() for s in synonyms}


def map_fields(record, synonyms, column_overrides=None):
    """Split a record into (named fields, unmapped columns)."""
    overrides = {header_key(k): v for k, v in (column_overrides or {}).items()}
    named, unmapped = {}, {}
    for column, value in record.items():
        key = header_key(column)
        name = overrides.get(key) or synonyms.get(key)
        if name and name not in named:
            named[name] = value
        else:
            unmapped[column] = value
    return named, unmapped


# ---------------------------------------------------------------- putting it together

def find_sources(config, input_dir):
    """Every lead file in input_dir with its letter. Returns (sources, warnings)."""
    input_dir = Path(input_dir)
    configured = {s["file"]: s for s in config.get("sources", [])}
    reference = set(config.get("reference_files", {}).values())
    used = {s["letter"] for s in configured.values()}
    sources, warnings = [], []

    for path in sorted(input_dir.iterdir()):
        if not path.is_file() or path.name in reference or path.suffix.lower() == ".md":
            continue
        if path.name in configured:
            sources.append({**configured[path.name], "path": path})
            continue
        match = re.match(r"portal_([a-z])_", path.name, re.IGNORECASE)
        letter = match.group(1).upper() if match else None
        if not letter or letter in used:
            letter = next(c for c in string.ascii_uppercase if c not in used)
        used.add(letter)
        sources.append({"file": path.name, "letter": letter, "path": path})
        warnings.append(f"{path.name}: not in config.yaml, read as source {letter}")
    return sources, warnings


def read_source(source, config):
    """Read one source file into RawLead records."""
    synonyms = build_synonym_map(config["fields"])
    records = read_records(source["path"], config["text_block_separator"])
    leads = []
    for position, (block_id, record) in enumerate(records, start=1):
        named, unmapped = map_fields(record, synonyms, source.get("columns"))
        own_id = block_id or str(named.get("id") or "").strip()
        lead_id = f"{source['letter']}:{own_id or f'r{position}'}"
        leads.append(RawLead(lead_id, source["letter"], source["file"], position,
                             named, unmapped, record))
    return leads


def read_all(config, input_dir):
    """Read every source. One bad file never stops the others. Returns (leads, problems)."""
    sources, problems = find_sources(config, input_dir)
    leads = []
    for source in sources:
        try:
            leads.extend(read_source(source, config))
        except (SourceError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            problems.append(f"{source['file']}: could not read ({exc})")
    return leads, problems
