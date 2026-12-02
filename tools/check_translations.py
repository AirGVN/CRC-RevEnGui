#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Check the language files of CRC RevEnGui.

Usage:
    python tools/check_translations.py            # check every lang/*.json
    python tools/check_translations.py it fr      # check only these languages
    python tools/check_translations.py --strict   # missing keys are errors too

For every language file it reports:
  - errors:   invalid JSON, values that are not text, {placeholders} that do
              not match the English reference (the program would fall back
              to English for that text);
  - warnings: keys missing from the file (the English text is shown instead)
              and keys that the reference does not know about.
It also checks that every key used by reveng_gui.pyw exists in lang/en.json.

Exit code: 0 if there are no errors, 1 otherwise.

Copyright (C) 2026  CRC RevEnGui contributors
License: GNU GPL version 3 or later, see LICENSE.
"""

import json
import os
import re
import string
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG_DIR = os.path.join(ROOT, "lang")
SOURCE = os.path.join(ROOT, "reveng_gui.pyw")
BASE = "en"
KEY_RE = re.compile(r'"((?:top|tab|bottom|status|preview|log|lang|error|field|common|input|model|'
                    r'calc|io|search|col|catalog)\.[A-Za-z0-9_.]+)"')


def placeholders(text):
    names = set()
    for _, field, _, _ in string.Formatter().parse(text):
        if field is not None:
            names.add(field)
    return names


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("the file must contain a JSON object")
    return data


def texts(data):
    return {k: v for k, v in data.items() if not k.startswith("_")}


def main(argv):
    strict = "--strict" in argv
    wanted = [a for a in argv if not a.startswith("--")]
    errors = warnings = 0

    try:
        base = texts(load(os.path.join(LANG_DIR, BASE + ".json")))
    except (OSError, ValueError) as e:
        print("ERROR  lang/{}.json: {}".format(BASE, e))
        return 1

    # keys used by the program must exist in the reference file
    try:
        used = set(KEY_RE.findall(open(SOURCE, encoding="utf-8").read()))
    except OSError:
        used = set()
    for key in sorted(used - set(base)):
        print("ERROR  lang/{}.json: key used by the program is missing: {}".format(BASE, key))
        errors += 1
    for key in sorted(set(base) - used) if used else []:
        print("warn   lang/{}.json: key not used by the program: {}".format(BASE, key))
        warnings += 1

    codes = wanted or sorted(n[:-5] for n in os.listdir(LANG_DIR) if n.endswith(".json"))
    for code in codes:
        name = "lang/{}.json".format(code)
        try:
            data = load(os.path.join(LANG_DIR, code + ".json"))
        except (OSError, ValueError) as e:
            print("ERROR  {}: {}".format(name, e))
            errors += 1
            continue
        meta = data.get("_meta")
        if not isinstance(meta, dict) or not meta.get("name"):
            print("ERROR  {}: \"_meta\" must contain the language \"name\" shown in the menu".format(name))
            errors += 1
        values = texts(data)
        missing = [k for k in base if k not in values]
        extra = [k for k in values if k not in base]
        for key, value in values.items():
            if not isinstance(value, str):
                print("ERROR  {}: {}: the value must be text".format(name, key))
                errors += 1
                continue
            if key not in base:
                continue
            try:
                got, want = placeholders(value), placeholders(base[key])
            except ValueError as e:
                print("ERROR  {}: {}: invalid braces ({})".format(name, key, e))
                errors += 1
                continue
            if got != want:
                print("ERROR  {}: {}: placeholders {} should be {}".format(
                    name, key, sorted(got) or "none", sorted(want) or "none"))
                errors += 1
        for key in missing:
            print("{}  {}: missing key (English is used): {}".format(
                "ERROR" if strict else "warn ", name, key))
        for key in extra:
            print("warn   {}: unknown key (ignored): {}".format(name, key))
        if strict:
            errors += len(missing)
        else:
            warnings += len(missing)
        warnings += len(extra)
        done = len(base) - len(missing)
        print("{}: {}/{} texts translated ({:.0f}%)".format(name, done, len(base), 100.0 * done / len(base)))

    print("\n{} error(s), {} warning(s)".format(errors, warnings))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
