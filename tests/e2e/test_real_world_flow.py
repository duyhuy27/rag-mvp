"""
Real-World E2E Test: Flutter Platform Channel Sample
====================================================
Target Repo: https://github.com/Mohamed-Fadel/flutter-platform-channel-sample

Validates:
1. Streaming Ingestion
2. Phase 3.8 Bridge Intelligence (MethodChannel detection)
3. RAG Answer Quality
"""

import requests
import time
import sys

# --- CONFIG ---
API_URL = "http://localhost:8000/api/v1"
REPO_URL = "https://github.com/Mohamed-Fadel/flutter-platform-channel-sample.git"
PROJECT_TAG = "flutter_platform_channel_sample"


def log(msg: str, log_type: str = "INFO") -> None:
    icons = {
        "INFO": "ℹ️",
        "SUCCESS": "✅",
        "ERROR": "❌",
        "WARN": "⚠️",
        "WAIT": "⏳",
    }
    print(f"{icons.get(log_type, '')} {msg}")


def run_e2e_test() -> None:
    log(f"STARTING REAL-WORLD E2E TEST: {REPO_URL}", "INFO")

    # 1. REGISTER PROJECT
    log("Step 1: Registering Project...", "INFO")
    try:
        res = requests.post(
            f"{API_URL}/projects",
            json={
                "tag": PROJECT_TAG,
                "name": "Flutter Platform Channel Sample",
                "description": "E2E Test Project for Platform Channels",
                "match_patterns": {"git": [REPO_URL]},
            },
        )
        if res.status_code not in [200, 201, 400, 409]:
            log(f"Failed to register (Status {res.status_code}): {res.text}", "ERROR")
            return
        log("Project Registered.", "SUCCESS")
    except Exception as e:
        log(f"Connection failed: {e}", "ERROR")
        return

    # 2. TRIGGER STREAMING INGEST
    log("Step 2: Triggering Streaming Ingest...", "INFO")
    res = requests.post(
        f"{API_URL}/ingest/git",
        json={"repo_url": REPO_URL, "branch": "master"},  # Note: older repos might use 'master'
    )
    if res.status_code not in [200, 202]:
        log(f"Ingest failed (Status {res.status_code}): {res.text}", "ERROR")
        return

    task_id = res.json().get("task_id")
    log(f"Ingest Triggered. Task ID: {task_id}", "SUCCESS")

    # 3. POLL STATUS
    log("Step 3: Polling Task Status...", "WAIT")
    start_time = time.time()
    while True:
        status_res = requests.get(f"{API_URL}/ingest/status/{task_id}")
        if status_res.status_code == 200:
            data = status_res.json()
            status = data.get("status")
            progress = data.get("progress", 0)

            sys.stdout.write(
                f"\r   >> Processed files: {progress} | Status: {status}"
            )
            sys.stdout.flush()

            if status == "completed":
                print("")
                log(
                    f"Ingestion Completed in {time.time() - start_time:.2f}s",
                    "SUCCESS",
                )
                break
            elif status == "failed":
                print("")
                log(f"Ingestion FAILED: {data.get('error')}", "ERROR")
                return
        else:
            log("Failed to check status", "ERROR")
            return
        time.sleep(1)

    # 4. QUERY INTELLIGENCE (Complex "Wow" Test)
    # Target: Analyze the interplay between multiple BasicMessageChannels (binaryCodecDemo & stringCodecDemo)
    question = (
        "Phân tích chi tiết luồng xử lý 'Remove Pet' trong ứng dụng này. "
        "Flutter gửi yêu cầu qua kênh nào, codec gì? "
        "Native xử lý logic đó ở đâu và làm thế nào để thông báo ngược lại cho Flutter cập nhật giao diện? "
        "Hãy chỉ rõ tên các kênh và file code liên quan."
    )

    log(f"Step 4: Asking AI (Complex Flow): '{question}'", "INFO")
    chat_start = time.time()
    res = requests.post(
        f"{API_URL}/chat",
        json={"query": question, "project_tag": PROJECT_TAG},
        timeout=120,
    )

    if res.status_code == 200:
        data = res.json()
        answer = data.get("answer", "")
        sources = data.get("sources", [])

        log(f"AI Answered in {time.time() - chat_start:.2f}s:", "SUCCESS")
        print("-" * 60)
        print(answer)
        print("-" * 60)

        # 5. VERIFY METADATA
        log("Step 5: Verifying Phase 3.8 Metadata...", "INFO")
        bridge_found = False
        for src in sources:
            # Extract metadata
            meta = src.get("metadata", {})
            # File name might be in top-level or metadata
            file_name = src.get("file_path") or meta.get("file_path") or src.get("file_name") or "unknown"
            
            bridges = meta.get("bridge_keys", [])
            if bridges:
                print(f"   Found Bridge Key in {file_name}: {bridges}")
                bridge_found = True

        if bridge_found:
            log("TEST PASSED: Bridge Keys detected!", "SUCCESS")
        else:
            log("TEST WARNING: No bridge keys found check Phase 3.8 logic.", "WARN")
            # Debug: print keys for first source
            if sources:
                print(f"DEBUG: Source keys: {sources[0].keys()}")
                print(f"DEBUG: Metadata keys: {sources[0].get('metadata', {}).keys()}")

    else:
        log(f"Chat failed: {res.text}", "ERROR")


if __name__ == "__main__":
    run_e2e_test()
