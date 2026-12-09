import os

os.environ["PYTHONUTF8"] = "1"

import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
