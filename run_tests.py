#!/usr/bin/env python3
"""
Test runner script for Aurora Text-to-SQL system.
"""

import subprocess
import sys
import os

def run_tests():
    """Run the complete test suite."""
    print("=" * 60)
    print("Aurora Text-to-SQL Test Suite")
    print("=" * 60)

    # Run pytest with coverage
    cmd = [
        sys.executable, "-m", "pytest",
        "tests/",
        "--verbose",
        "--tb=short",
        "--cov=.",
        "--cov-report=term-missing",
        "--cov-report=html:htmlcov"
    ]

    try:
        result = subprocess.run(cmd, cwd=os.getcwd())
        return result.returncode == 0
    except Exception as e:
        print(f"Error running tests: {e}")
        return False

if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)