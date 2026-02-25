#!/usr/bin/env python3
"""
Test gửi MR report qua Telegram với config thật.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.gitlab_service import get_gitlab_service
from app.services.telegram_service import get_telegram_service
from app.core.neo4j_driver import get_neo4j_driver
from app.agents.orchestrator import ReviewOrchestrator


async def test_telegram_send():
    """Test gửi report qua Telegram."""
    print("=" * 80)
    print("TEST: Gửi MR Report qua Telegram")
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
        # 1. Fetch MR details
        print(f"\n📋 Step 1: Fetching MR details...")
        gitlab_service = await get_gitlab_service()
        details = await gitlab_service.get_merge_request_details(mr_url)
        mr_info = details.get("mr_info", {})
        mr_diff = await gitlab_service.get_merge_request_diff(mr_url)
        
        print(f"✅ MR fetched:")
        print(f"  - Title: {mr_info.get('title', 'N/A')}")
        print(f"  - Author: {mr_info.get('author', {}).get('username', 'N/A')}")
        print(f"  - Diff size: {len(mr_diff)} chars")
        
        # 2. Run analysis
        print(f"\n📋 Step 2: Running analysis...")
        mr_description = mr_info.get("description", "") or ""
        combined_description = f"""MR Title: {mr_info.get('title', '')}

MR Description:
{mr_description}

Jira Description:
{jira_description}"""
        
        neo4j_driver = await get_neo4j_driver()
        orchestrator = ReviewOrchestrator(neo4j_driver)
        
        result = await orchestrator.run({
            "jira_description": combined_description,
            "mr_diff": mr_diff,
        })
        
        report = result.get("final_report", "")
        print(f"✅ Analysis completed!")
        print(f"  - Report length: {len(report)} chars")
        print(f"  - Impact paths: {len(result.get('impact_paths', []))}")
        print(f"  - Ghost bridges: {len(result.get('ghost_bridges', []))}")
        
        # 3. Send to Telegram
        print(f"\n📋 Step 3: Sending report to Telegram...")
        telegram_service = get_telegram_service()
        
        telegram_sent = await telegram_service.send_review_report(
            report=report,
            mr_url=mr_url,
            chat_id=None  # Use default from config
        )
        
        if telegram_sent:
            print(f"✅ Report sent to Telegram successfully!")
            print(f"  - Chat ID: 7790058296")
            print(f"  - Check your Telegram for the report!")
        else:
            print(f"❌ Failed to send to Telegram")
        
        # 4. Show report preview
        print(f"\n📄 Report Preview (first 800 chars):")
        print("-" * 80)
        print(report[:800])
        print("-" * 80)
        
        return telegram_sent
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_api_endpoint_with_telegram():
    """Test API endpoint với Telegram config."""
    print("\n" + "=" * 80)
    print("TEST: API Endpoint với Telegram")
    print("=" * 80)
    
    import httpx
    
    mr_url = "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter/-/merge_requests/94"
    jira_description = """Build 1071657 - Format thẻ nhớ issues"""
    
    payload = {
        "mr_url": mr_url,
        "jira_description": jira_description,
        "reviewer_description": "Test review từ script với Telegram",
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
                
                if result.get('telegram_sent'):
                    print(f"\n✅ Report đã được gửi đến Telegram!")
                    print(f"  - Check chat ID: 7790058296")
                else:
                    print(f"\n⚠️  Telegram sending failed")
                
                # Show report preview
                report = result.get('report', '')
                print(f"\n📄 Report Preview (first 500 chars):")
                print("-" * 80)
                print(report[:500])
                print("-" * 80)
                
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
        import traceback
        traceback.print_exc()
        return None


async def main():
    """Run Telegram tests."""
    print("\n" + "=" * 80)
    print("TELEGRAM INTEGRATION TEST")
    print("=" * 80)
    print("\n📝 Note: Nếu không config Telegram, report vẫn được trả về trong API response")
    print("   User có thể xem report trong UI hoặc API response JSON\n")
    
    # Test direct Telegram send
    telegram_sent = await test_telegram_send()
    
    # Test API endpoint
    api_result = await test_api_endpoint_with_telegram()
    
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    print(f"✅ Direct Telegram Send: {'PASSED' if telegram_sent else 'FAILED'}")
    print(f"✅ API Endpoint với Telegram: {'PASSED' if api_result and api_result.get('telegram_sent') else 'FAILED'}")
    print("\n💡 Report location:")
    print("   - API Response: JSON field 'report'")
    print("   - Telegram: Chat ID 7790058296 (nếu telegram_sent = true)")
    print("   - UI: Hiển thị trong main area sau khi analyze")


if __name__ == "__main__":
    asyncio.run(main())
