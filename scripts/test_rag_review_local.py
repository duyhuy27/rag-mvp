
import asyncio
import logging
import os
import sys

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.core.neo4j_driver import get_neo4j_driver
from app.agents.orchestrator import ReviewOrchestrator
from app.services.vector_store import get_vector_service, init_vector_service
from app.services.embedding_service import get_embedding_service, init_embedding_service

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# MOCK DATA from MR 94 description
JIRA_DESC = """
Đăng nhập tk: 0968960602/Abc@12345
Chọn 1 cam Tuya
Vào Cài đặt > Thẻ nhớ
Chọn Format thẻ nhớ
Kiểm tra popup thông báo Format thẻ nhớ
Thực hiện Format thẻ nhớ
Tại màn Cài đăt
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
9. Vào lại màn Cài đặt thẻ nhớ không hiển thị popup thông báo thẻ nhớ đang format 
"""

# Mock diff fixing the issue (Simulation)
MR_DIFF = """
diff --git a/lib/modules/camera/setting/memory_card/setting_memory_card_mode_view.dart b/lib/modules/camera/setting/memory_card/setting_memory_card_mode_view.dart
index 4a1b2c3..5d6e7f8 100644
--- a/lib/modules/camera/setting/memory_card/setting_memory_card_mode_view.dart
+++ b/lib/modules/camera/setting/memory_card/setting_memory_card_mode_view.dart
@@ -130,7 +130,7 @@ class _SettingMemoryCardModeViewState extends State<SettingMemoryCardModeView> {
                                     child: OHText.bodyMedium(
                                       'Hủy',
-                                      color: OHColors.white,
+                                      color: OHColors.black, // Fix color
                                     ),
                                     onTap: () {
                                       Navigator.pop(context);
@@ -145,7 +145,7 @@ class _SettingMemoryCardModeViewState extends State<SettingMemoryCardModeView> {
                                     child: OHText.bodyMedium(
                                       'Đồng ý',
                                       color: OHColors.white,
                                     ),
-                                    backgroundColor: OHColors.primary,
+                                    backgroundColor: OHColors.red, // Fix background
                                     onTap: () async {
                                       Navigator.pop(context);
                                       await controller.formatSDCard();
+                                      // Show toast success
+                                      OneToast.show(text: "Đã format thẻ nhớ thành công");
                                     },
                                   ),
diff --git a/lib/modules/camera/setting/setting_camera_controller.dart b/lib/modules/camera/setting/setting_camera_controller.dart
index 1a2b3c4..9d8e7f6 100644
--- a/lib/modules/camera/setting/setting_camera_controller.dart
+++ b/lib/modules/camera/setting/setting_camera_controller.dart
@@ -1375,6 +1375,8 @@ class SettingCameraController extends GetxController {
   Future<void> formatSDCard() async {
     try {
       isLoading.value = true;
+      // Fix: Update status immediately
+      sdCardStatus.value = SDCardStatus.formatting;
       await repository.formatSDCard(deviceId: deviceId);
       // Listener will handle success event 100
     } catch (e) {
"""

async def main():
    logger.info("🚀 Starting RAG Review Test for MR 94...")
    
    settings = get_settings()
    
    # 1. Initialize Services
    driver = await get_neo4j_driver()
    
    logger.info("Initializing Embedding Service...")
    await init_embedding_service(settings)
    embedding_service = await get_embedding_service()
    
    logger.info("Initializing Vector Service...")
    await init_vector_service(settings)     # FIXED: use init_vector_service + await
    vector_service = await get_vector_service()
    
    # 2. Setup Orchestrator
    orchestrator = ReviewOrchestrator(
        neo4j_driver=driver,
        project_type="flutter",
        vector_service=vector_service,
        embedding_service=embedding_service,
    )
    
    # 3. Run Analysis
    inputs = {
        "jira_description": JIRA_DESC,
        "mr_diff": MR_DIFF,
        "full_health_check": False,
        "project_type": "flutter"
    }
    
    logger.info("🏃 Running Orchestrator...")
    result = await orchestrator.run(inputs)
    
    # 4. Print Results
    print("\n" + "="*50)
    print("ANALYSIS RESULT")
    print("="*50)
    
    print(f"\nExample Extracted Features: {result.get('extracted_features')}")
    print(f"Detected Flow Type: {result.get('flow_type')}")
    print(f"Detected Flow Feature: {result.get('flow_feature')}")
    
    rag_context = result.get('rag_context', [])
    print(f"\nRAG Context Retrieved: {len(rag_context)} chunks")
    print("-" * 30)
    for i, chunk in enumerate(rag_context[:5]): # Show top 5 chunks headers
        first_line = chunk.split('\n')[0]
        print(f"{i+1}. {first_line}")
    if len(rag_context) > 5:
        print("...")
        
    print("\n" + "="*50)
    print("FINAL REPORT PREVIEW")
    print("="*50)
    print(result.get("final_report", "NO REPORT GENERATED"))
    
    # Cleanup
    await driver.close()
    await vector_service.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
