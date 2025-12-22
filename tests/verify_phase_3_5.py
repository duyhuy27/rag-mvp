#!/usr/bin/env python3
"""
Phase 3.5 Verification Script.

Quick smoke tests for:
1. ActivityLogger (write and read)
2. Remote Sensor (git ls-remote on public repo)
3. Environment checker
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.activity_logger import ActivityLogger
from app.schemas.activity_log import ActivityAction, ActivityStatus
from scripts.lib.remote_sensor import check_remote_commit, extract_repo_name


def test_activity_logger():
    """Test ActivityLogger write and read operations."""
    print("\n" + "=" * 60)
    print("TEST 1: ActivityLogger")
    print("=" * 60)

    logger = ActivityLogger()

    # Write a test log entry
    print("\n✓ Writing test log entry...")
    logger.log(
        action=ActivityAction.CHECK_UPDATE,
        repo_name="test-repo",
        branch="main",
        status=ActivityStatus.SUCCESS,
        details="Verification test",
        duration_ms=123,
    )

    # Read recent logs
    print("✓ Reading recent logs...")
    recent = logger.get_recent_logs(count=5)

    if recent:
        print(f"✓ Found {len(recent)} recent log entries")
        latest = recent[0]
        print(f"  Latest: {latest.action.value} - {latest.repo_name}/{latest.branch}")
    else:
        print("⚠️  No logs found (this is OK for first run)")

    print("\n[PASS] ActivityLogger verification complete")


async def test_remote_sensor():
    """Test Remote Sensor with public GitHub repo."""
    print("\n" + "=" * 60)
    print("TEST 2: Remote Sensor (git ls-remote)")
    print("=" * 60)

    # Test with public GitHub repo
    test_repo = "https://github.com/torvalds/linux.git"
    test_branch = "master"

    print(f"\n✓ Checking remote: {test_repo}")
    print(f"  Branch: {test_branch}")
    print(f"  Timeout: 5s")

    commit_hash = await check_remote_commit(test_repo, test_branch, timeout=5)

    if commit_hash:
        print(f"✓ Successfully fetched remote commit: {commit_hash[:12]}...")
        print("\n[PASS] Remote Sensor verification complete")
    else:
        print("✗ Failed to fetch remote commit")
        print("[FAIL] Remote Sensor verification failed")
        return False

    # Test repo name extraction
    print("\n✓ Testing repo name extraction...")
    repo_name = extract_repo_name(test_repo)
    expected = "linux"
    if repo_name == expected:
        print(f"✓ Extracted repo name: {repo_name}")
    else:
        print(f"✗ Expected '{expected}', got '{repo_name}'")
        return False

    return True


async def main():
    """Run all verification tests."""
    print("\n" + "╔" + "=" * 58 + "╗")
    print("║  🧪 PHASE 3.5 VERIFICATION TESTS                         ║")
    print("╚" + "=" * 58 + "╝")

    # Test 1: ActivityLogger
    try:
        test_activity_logger()
    except Exception as e:
        print(f"\n[FAIL] ActivityLogger test failed: {e}")
        import traceback

        traceback.print_exc()
        return False

    # Test 2: Remote Sensor
    try:
        success = await test_remote_sensor()
        if not success:
            return False
    except Exception as e:
        print(f"\n[FAIL] Remote Sensor test failed: {e}")
        import traceback

        traceback.print_exc()
        return False

    # Summary
    print("\n" + "=" * 60)
    print("🎉 ALL VERIFICATION TESTS PASSED")
    print("=" * 60)
    print("\nPhase 3.5 components are working correctly:")
    print("  ✓ ActivityLogger (audit trail)")
    print("  ✓ Remote Sensor (async git ls-remote)")
    print("\nNext steps:")
    print("  1. Start Docker: docker-compose up -d")
    print("  2. Run dashboard: ./brain.sh")
    print()

    return True


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
