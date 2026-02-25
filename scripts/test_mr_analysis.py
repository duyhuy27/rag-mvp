#!/usr/bin/env python3
"""
Test MR Analysis với data thật từ GitLab.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.gitlab_service import GitLabService, get_gitlab_service
from app.core.config import get_settings


async def test_mr_fetching():
    """Test fetching MR details từ GitLab."""
    print("=" * 80)
    print("TEST 1: Fetching MR Details từ GitLab")
    print("=" * 80)
    
    mr_url = "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter/-/merge_requests/94"
    
    try:
        gitlab_service = await get_gitlab_service()
        
        print(f"\n📋 Fetching MR: {mr_url}")
        details = await gitlab_service.get_merge_request_details(mr_url)
        
        mr_info = details.get("mr_info", {})
        print(f"\n✅ MR Details fetched successfully!")
        print(f"  - Title: {mr_info.get('title', 'N/A')}")
        print(f"  - Author: {mr_info.get('author', {}).get('username', 'N/A')}")
        print(f"  - State: {mr_info.get('state', 'N/A')}")
        print(f"  - Web URL: {mr_info.get('web_url', 'N/A')}")
        print(f"  - Description length: {len(mr_info.get('description', ''))} chars")
        
        # Test diff fetching
        print(f"\n📋 Fetching MR Diff...")
        diff = await gitlab_service.get_merge_request_diff(mr_url)
        print(f"✅ Diff fetched: {len(diff)} characters")
        print(f"  - First 200 chars: {diff[:200]}...")
        
        return details, diff
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return None, None


async def test_mr_analysis():
    """Test full MR analysis workflow."""
    print("\n" + "=" * 80)
    print("TEST 2: Full MR Analysis Workflow")
    print("=" * 80)
    
    mr_url = "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter/-/merge_requests/94"
    jira_description = """Build 1071657
Step:

Đăng nhập tk: 0968960602/Abc@12345
Chọn 1 cam Tuya
Vào Cài đặt > Thẻ nhớ
Chọn Format thẻ nhớ
Kiểm tra popup thông báo Format thẻ nhớ
Thực hiện Format thẻ nhớ
Tại màn Cài đặt
Kiểm tra trạng thái thẻ nhớ
Vào lại màn Cài đặt thẻ nhớ
KQTT:

5. Sai màu button Hủy, Đồng ý
6. Đồng ý format thẻ nhớ, di chuyển về Cài đặt hiển thị toast báo đã format thành công
8. Trạng thái thẻ nhớ không đổi vẫn hiển thị "dung lượng đã dùng/tổng dung lượng"
9. Vào lại màn Cài đặt thẻ nhớ không hiển thị popup thông báo thẻ nhớ đang format
KQMM:

5. button Hủy nền Xám chữ Đen, Đồng ý nền Đỏ chữ Trắng
6. Di chuyển về Cài đặt hiển thị không hiển thị toast báo đã format thành công
8. Trạng thái thẻ nhớ đổi thành "Không có thẻ nhớ" rồi đến "0/Tổng dung lượng", lúc này mới báo format thành công
9. Vào lại màn Cài đặt thẻ nhớ không hiển thị popup thông báo thẻ nhớ đang format (tham khảo IOS)
title: [AND] [Camera Tuya] [Thẻ nhớ] Format thẻ nhớ báo toast sớm, vào màn Cài đặt thẻ nhớ không hiện popup báo đang format thẻ nhớ"""
    
    try:
        from app.core.neo4j_driver import get_neo4j_driver
        from app.agents.orchestrator import ReviewOrchestrator
        
        # Get services
        gitlab_service = await get_gitlab_service()
        neo4j_driver = await get_neo4j_driver()
        
        print(f"\n📋 Fetching MR details and diff...")
        details = await gitlab_service.get_merge_request_details(mr_url)
        mr_info = details.get("mr_info", {})
        mr_diff = await gitlab_service.get_merge_request_diff(mr_url)
        
        print(f"✅ MR data fetched")
        print(f"  - MR Title: {mr_info.get('title', 'N/A')}")
        print(f"  - Diff size: {len(mr_diff)} chars")
        
        # Combine descriptions
        mr_description = mr_info.get("description", "") or ""
        combined_description = f"""MR Title: {mr_info.get('title', '')}

MR Description:
{mr_description}

Jira Description:
{jira_description}"""
        
        print(f"\n📋 Running Review Orchestrator...")
        orchestrator = ReviewOrchestrator(neo4j_driver)
        
        result = await orchestrator.run({
            "jira_description": combined_description,
            "mr_diff": mr_diff,
        })
        
        print(f"\n✅ Analysis completed!")
        print(f"  - Impact paths: {len(result.get('impact_paths', []))}")
        print(f"  - Ghost bridges: {len(result.get('ghost_bridges', []))}")
        print(f"  - Missing entities: {len(result.get('missing_entities', []))}")
        print(f"  - Reasoning trace steps: {len(result.get('reasoning_trace', []))}")
        
        # Show report preview
        report = result.get("final_report", "")
        print(f"\n📄 Report Preview (first 500 chars):")
        print("-" * 80)
        print(report[:500])
        print("-" * 80)
        
        # Show reasoning trace
        reasoning = result.get("reasoning_trace", [])
        if reasoning:
            print(f"\n🧠 Reasoning Trace (first 5 steps):")
            for i, step in enumerate(reasoning[:5], 1):
                print(f"  {i}. {step}")
        
        return result
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return None


async def test_api_endpoint():
    """Test API endpoint via HTTP."""
    print("\n" + "=" * 80)
    print("TEST 3: Testing API Endpoint (requires running server)")
    print("=" * 80)
    
    import httpx
    
    mr_url = "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter/-/merge_requests/94"
    jira_description = """Build 1071657 - Format thẻ nhớ issues"""
    
    payload = {
        "mr_url": mr_url,
        "jira_description": jira_description,
        "reviewer_description": "Test review từ script",
    }
    
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            print(f"\n📋 Calling POST /api/v1/review/analyze-from-mr...")
            response = await client.post(
                "http://localhost:8000/api/v1/review/analyze-from-mr",
                json=payload
            )
            
            if response.status_code == 200:
                result = response.json()
                print(f"\n✅ API call successful!")
                print(f"  - Status: {result.get('status')}")
                print(f"  - MR Title: {result.get('mr_title')}")
                print(f"  - MR Author: {result.get('mr_author')}")
                print(f"  - Impact paths: {result.get('impact_paths_count')}")
                print(f"  - Ghost bridges: {result.get('ghost_bridges_count')}")
                print(f"  - Telegram sent: {result.get('telegram_sent')}")
                print(f"\n📄 Report (first 300 chars):")
                print(result.get('report', '')[:300])
                return result
            else:
                print(f"\n❌ API call failed: {response.status_code}")
                print(f"  Response: {response.text}")
                return None
                
    except httpx.ConnectError:
        print(f"\n⚠️  Server not running. Start with: uvicorn app.main:app --reload")
        return None
    except Exception as e:
        print(f"\n❌ Error: {e}")
        return None


async def main():
    """Run all tests."""
    print("\n" + "=" * 80)
    print("COMPREHENSIVE MR ANALYSIS TEST")
    print("=" * 80)
    
    # Test 1: MR Fetching
    details, diff = await test_mr_fetching()
    
    if details:
        # Test 2: Full Analysis
        analysis_result = await test_mr_analysis()
        
        # Test 3: API Endpoint (if server running)
        api_result = await test_api_endpoint()
    
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    print("✅ MR Fetching: PASSED" if details else "❌ MR Fetching: FAILED")
    print("✅ Analysis Workflow: PASSED" if analysis_result else "❌ Analysis Workflow: FAILED")
    print("✅ API Endpoint: PASSED" if api_result else "⚠️  API Endpoint: SKIPPED (server not running)")


if __name__ == "__main__":
    asyncio.run(main())
