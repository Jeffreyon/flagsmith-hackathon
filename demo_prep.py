#!/usr/bin/env python
"""One-shot demo prep: generates experiment data for both variants.

Run this before the demo to ensure supervisor has ≥30 exposures per variant.
"""
from __future__ import annotations

import subprocess
import sys
import time

from common import patch_feature_state


def run(cmd: list[str]) -> None:
    print(f"$ {' '.join(cmd)}")
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        sys.exit(result.returncode)


def main() -> None:
    print("=== DEMO PREP ===")

    # 1. Reset to v1_good
    print("\n1. Resetting flag to v1_good...")
    patch_feature_state("agent.prompt.version", value="v1_good")
    time.sleep(1)

    # 2. Generate v1_good volume
    print("\n2. Generating v1_good conversations (40)...")
    run([sys.executable, "simulate.py", "--count", "40", "--seed", "1", "--label", "v1_good", "--delay", "0.01"])

    # 3. Flip to v2_regression
    print("\n3. Flipping flag to v2_regression...")
    patch_feature_state("agent.prompt.version", value="v2_regression")
    time.sleep(1)

    # 4. Generate v2_regression volume
    print("\n4. Generating v2_regression conversations (40)...")
    run([sys.executable, "simulate.py", "--count", "40", "--seed", "2", "--label", "v2_regression", "--delay", "0.01"])

    # 5. Verify experiment data
    print("\n5. Verifying experiment results...")
    run([sys.executable, "supervisor.py", "--once"])

    print("\n[OK] Demo ready. Next steps:")
    print("   python agent.py              # interactive v2 (shows regression)")
    print("   python supervisor.py --once  # prints draft")
    print("   python approval.py           # type 'y' to approve")
    print("   cat incident.md              # show incident note")


if __name__ == "__main__":
    main()