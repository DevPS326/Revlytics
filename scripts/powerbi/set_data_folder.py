"""
Point the Power BI project (dashboard/Revlytics.pbip) at this checkout's data/powerbi/ folder.

Power Query needs an absolute path, so the DataFolder parameter is stored in
dashboard/Revlytics.SemanticModel/definition/expressions.tmdl. Run this once after
cloning, then open the .pbip in Power BI Desktop and click Refresh.

    python scripts/powerbi/set_data_folder.py            # use this checkout
    python scripts/powerbi/set_data_folder.py --reset    # restore the placeholder before committing

(dashboard/powerbi.pbix already contains the data and does not need this step.)
"""

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPRESSIONS = ROOT / "dashboard" / "Revlytics.SemanticModel" / "definition" / "expressions.tmdl"
PLACEHOLDER = "C:\\Revlytics\\data\\powerbi\\"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="write the placeholder path")
    args = parser.parse_args()
    folder = PLACEHOLDER if args.reset else str(ROOT / "data" / "powerbi") + "\\"
    text = EXPRESSIONS.read_text(encoding="utf-8")
    new, n = re.subn(r'(expression DataFolder = ")[^"]*(")', lambda m: m.group(1) + folder + m.group(2), text)
    if n != 1:
        raise SystemExit("DataFolder parameter not found in expressions.tmdl")
    EXPRESSIONS.write_text(new, encoding="utf-8", newline="\n")
    print(f"DataFolder = {folder}")


if __name__ == "__main__":
    main()
