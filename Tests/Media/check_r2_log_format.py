#!/usr/bin/env python3
"""Static ABI contract for the first variadic log argument."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
source = root / "Sources/Features/DYYYHideMessageAndMinePageHooks.m"
text = source.read_text()
calls = re.findall(r'NSLog\(@"([^"\n]*)",\s*logLabel,', text, re.S)
assert len(calls) == 12, f"expected 12 active logLabel arguments, found {len(calls)}"
formats = []
for format_string in calls:
    match = re.search(r'%(?:@|s)', format_string)
    formats.append(match.group(0) if match else None)
bad = sum(value != "%s" for value in formats)
if bad:
    print(f"FAIL: {bad}/{len(formats)} const char * logLabel arguments use non-string specifiers")
    sys.exit(1)
print(f"PASS: all {len(formats)} const char * logLabel arguments use %s")
