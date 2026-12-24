#!/usr/bin/env python3
"""icontool: contributor helper for iOSIconPack.

The commands live in the icontool_lib package beside this file. Run
`python scripts/icontool.py --help` for the list.
"""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS = str(Path(__file__).resolve().parent)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from icontool_lib import appfilter, audits, cli, common, release, requests  # noqa: E402

# set_era.py and the tests use helpers as icontool.<name>, so every name the
# package defines or imports stays reachable here.
for _module in (common, appfilter, audits, requests, release, cli):
    globals().update({name: value for name, value in vars(_module).items() if not name.startswith("__")})
del _module

if __name__ == "__main__":
    sys.exit(cli.main())
