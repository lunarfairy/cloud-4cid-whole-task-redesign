"""Smoke test of the design-analysis code: default alpha, outcome names and a frozen seeded Type I result.
Usage: python scripts/test_power.py (about 10 s)."""
import os, sys, inspect
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from wt4cid import power2 as P
assert inspect.signature(P.simulate).parameters["alpha"].default == 0.05
o = P.simulate(J=24, eff=(0, 0, 0), icc=0.15, reps=400, seed=12345)
for k in ["rej_near", "rej_design", "rej_both", "rej_any", "rej_far_gated", "rej_far_alone", "rej_near_unadj"]:
    assert k in o and k + "_mcse" in o, k
assert abs(o["rej_any"] - 0.065) < 1e-12 and abs(o["rej_far_gated"] - 0.025) < 1e-12, o
assert o["rej_any"] < 0.05 + 3 * o["rej_any_mcse"]
print("power smoke test passed: global-null familywise rejection", o["rej_any"])
