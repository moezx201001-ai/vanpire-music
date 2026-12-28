"""Reads the smoke's AppUpdate log lines and says whether the updater actually offered a newer build."""
import re
import sys


def key(v):
    return [int(x) for x in re.findall(r"\d+", v)]


lines = []
try:
    lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().splitlines()
except OSError:
    pass

net = [l for l in lines if "check network:" in l]
failed = [l for l in lines if "check network failed:" in l]
if not net and failed:
    print("UPDATER PROOF: FAIL (the check reached GitHub and failed: " + failed[-1].split("AppUpdate:")[-1].strip() + ")")
    sys.exit(0)
if not net:
    throttled = [l for l in lines if "due=false" in l]
    if throttled:
        print("UPDATER PROOF: FAIL (check was throttled, no network call: " + throttled[-1].split("AppUpdate:")[-1].strip() + ")")
    else:
        print("UPDATER PROOF: FAIL (no AppUpdate check logged)")
    sys.exit(0)

last = net[-1].split("AppUpdate:")[-1].strip()
m = re.search(r"installed=(\S+) available=(\S+)", last)
if not m:
    print("UPDATER PROOF: FAIL (unparsable line: " + last + ")")
    sys.exit(0)

installed, available = m.group(1), m.group(2)
if available == "none":
    print("UPDATER PROOF: FAIL (installed=" + installed + ", nothing offered)")
elif key(available) > key(installed):
    print("UPDATER PROOF: PASS (installed=" + installed + " offered=" + available + ")")
else:
    print("UPDATER PROOF: FAIL (installed=" + installed + " offered=" + available + ", not newer)")
