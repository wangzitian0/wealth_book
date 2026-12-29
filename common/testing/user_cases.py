"""Which user cases a run of the journeys proved, as Markdown for the job summary. It shows and blocks nothing.

    uv run --locked python -m common.testing.user_cases tmp/journeys.xml >> "$GITHUB_STEP_SUMMARY"

A case is done when a journey that is marked with it ran and passed, and no other journey of it failed or was skipped.
Only the runs that are named count: the browser journey runs in a job of its own.
"""

import sys
import xml.etree.ElementTree as ElementTree
from collections import defaultdict
from pathlib import Path

import yaml

CASES = Path(__file__).with_name("data") / "user_cases.yaml"


def proven(results: list[str]) -> set[str]:
    """The cases that the JUnit files of pytest prove. The journeys' conftest writes each mark into them."""
    passed: defaultdict[str, bool] = defaultdict(lambda: True)
    for path in results:
        for journey in ElementTree.parse(path).iter("testcase"):
            ok = all(journey.find(tag) is None for tag in ("failure", "error", "skipped"))
            for of in journey.iter("property"):
                if of.get("name") == "uc":
                    passed[of.get("value")] &= ok
    return {case for case, ok in passed.items() if ok}


def table(cases: list[dict], done: set[str]) -> str:
    count = sum(case["id"] in done for case in cases)
    lines = [f"### User cases: {count} / {len(cases)} done", "", "| Area | Done / total |", "|---|---:|"]
    for area in dict.fromkeys(case["area"] for case in cases):
        of_area = [case["id"] in done for case in cases if case["area"] == area]
        lines.append(f"| {area} | {sum(of_area)} / {len(of_area)} |")
    lines += ["", "<details><summary>Each case</summary>", "", "| Case | Title | Done |", "|---|---|---|"]
    lines += [f"| {case['id']} | {case['title']} | {'yes' if case['id'] in done else ''} |" for case in cases]
    return "\n".join([*lines, "", "</details>"])


if __name__ == "__main__":
    print(table(yaml.safe_load(CASES.read_text(encoding="utf-8")), proven(sys.argv[1:])))
