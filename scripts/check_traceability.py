"""Every test case and journey in test-cases.md must have an automated test, and the other way round."""
import re, sys
from pathlib import Path

root = Path(__file__).parent.parent
want = set(re.findall(r"^### ((?:TC-[A-Z]+|E2E)-\d\d):", (root / "test-cases.md").read_text(), re.M))
have = set()
for f in (root / "backend/tests").glob("test_*.py"):
    for name in re.findall(r"def (test_\w+)", f.read_text()):
        for area, nums in re.findall(r"tc_([a-z]+)((?:_\d\d)+)", name):
            have |= {f"TC-{area.upper()}-{n}" for n in nums.strip("_").split("_")}
        have |= {f"E2E-{n}" for n in re.findall(r"e2e_(\d\d)", name)}
print(f"{len(want & have)} of {len(want)} test cases are automated")
if want != have:
    sys.exit(f"No test: {sorted(want - have)}  Not in test-cases.md: {sorted(have - want)}")
