# Retrieval Quality Improvements - Hard Constraints

## 📋 Summary

This document outlines the improvements made to tighten retrieval quality and prevent the LLM from using irrelevant files (like localization files) as logic sources.

## 🎯 Problem Statement

The previous implementation had issues where:
1. **Localization files** (e.g., `vi_text.dart`, `en_text.dart`) were appearing in top retrieval results
2. The **LLM was not strict enough** about distinguishing between logic files and text/UI files
3. **Vector search** was matching keywords without understanding code context
4. The **prompt** was too general ("understand the big picture") rather than giving strict constraints

## ✅ Solutions Implemented

### 1. Hard Constraints in System Prompt (`app/core/prompts.py`)

#### A. Updated `<thinking_process>` with STRICT rules:

```diff
+ **CRITICAL HARD CONSTRAINTS (MUST FOLLOW):**
+ 1. ❌ **NEVER use localization/text files as logic source**
+    - Files like `vi_text.dart`, `en_text.dart`, `l10n/`, `assets/strings/` are ONLY for display text
+    - If these files appear in context, IGNORE them completely for logic analysis
+ 
+ 2. ❌ **DO NOT fabricate information**
+    - If you cannot find an exact MethodChannel name, say: "⚠️ Không tìm thấy tên channel chính xác"
+    - NEVER guess or make up channel names, method names, or file paths
+ 
+ 3. ✅ **Prioritize logic-containing files ONLY:**
+    - Focus on: `lib/controllers/`, `lib/services/`, `android/src/`, `ios/Classes/`
+    - Files with extensions: `.kt` (Kotlin), `.swift` (Swift), `.dart` (Dart logic files)
+ 
+ 4. 📊 **Technical accuracy FIRST, format SECOND**
```

#### B. Updated `<critical_constraints>` with file priorities:

```diff
+ 1. **File Type Priority (STRICT):**
+    - ✅ HIGH PRIORITY: `.kt`, `.swift`, `.m`, `.dart` in `/controllers/`, `/services/`
+    - ❌ IGNORE COMPLETELY: `/l10n/`, `/localization/`, `_text.dart`, `/assets/strings/`
```

#### C. Updated `<response_structure>` to emphasize evidence-based responses:

```diff
+ **PRIORITY: Technical Accuracy First, Format Second**
+ 
+ ### ⚠️ Phần Thiếu Context (Quan Trọng!)
+ - "⚠️ Không tìm thấy MethodChannel definition chính xác"
+ - "⚠️ Chỉ có file text/localization, không chứa business logic"
+ 
+ **REMEMBER:** Better to say "I don't have this information" than to fabricate details!
```

### 2. Enhanced Chunk Filtering (`app/services/chunk_filter.py`)

#### A. Added file path pattern detection:

```python
# File path patterns to EXCLUDE (non-logic files)
NON_LOGIC_FILE_PATTERNS = [
    # Localization files
    "/l10n/",
    "/localization/",
    "/i18n/",
    "_text.dart",  # e.g., vi_text.dart, en_text.dart
    "/strings/",
    "/assets/strings/",
    "/translations/",
    
    # Asset files
    "/assets/images/",
    "/assets/icons/",
    "/assets/fonts/",
    
    # Generated files
    ".g.dart",
    ".freezed.dart",
]

# Logic-containing directories (PRIORITY)
LOGIC_FILE_PATTERNS = [
    "/controllers/",
    "/services/",
    "/providers/",
    "/models/",
    "/repositories/",
    "/blocs/",
    "/cubits/",
    # Native
    "/android/src/",
    "/ios/Classes/",
    "/ios/Source/",
]
```

#### B. Added filtering methods:

```python
def is_non_logic_file(self, file_path: str) -> bool:
    """Check if file is localization/asset/non-logic file."""
    # Returns True for files that should be EXCLUDED
    
def is_logic_file(self, file_path: str) -> bool:
    """Check if file contains business logic."""
    # Returns True for high-priority logic files
```

#### C. Enhanced `filter_chunks()` with 3-phase filtering:

```python
# PHASE 1: Filter non-logic files (localization, assets, etc.)
if enable_file_filtering and self.is_non_logic_file(file_path):
    removed_non_logic += 1
    continue

# PHASE 2: Filter session management (if enabled)
if should_filter_session and self.is_pure_session_mgmt(content):
    removed_session += 1
    continue

# PHASE 3: Boost logic files (15% score increase)
if boost_logic_files and self.is_logic_file(file_path):
    chunk["score"] = min(1.0, original_score * 1.15)
    chunk["boosted"] = True
```

#### D. Re-ranking after boosting:

```python
# Re-sort by score after boosting logic files
if boost_logic_files:
    filtered.sort(key=lambda x: x.get("score", 0.0), reverse=True)
```

## 🔧 How It Works (End-to-End Flow)

### Before (Old Flow):
```
User Query: "wifi configuration"
   ↓
Vector Search → Returns: [vi_text.dart, WifiController.kt, en_text.dart]
   ↓
Chunk Filter → Filters only session mgmt
   ↓
LLM receives localization files → Confuses text with logic
   ↓
❌ Bad answer: "WiFi is configured in vi_text.dart"
```

### After (New Flow):
```
User Query: "wifi configuration"
   ↓
Vector Search → Returns: [vi_text.dart, WifiController.kt, en_text.dart, WifiService.dart]
   ↓
Chunk Filter (Phase 1) → Removes: vi_text.dart, en_text.dart (NON_LOGIC_FILE_PATTERNS)
   ↓
Chunk Filter (Phase 2) → Removes: session management chunks (if applicable)
   ↓
Chunk Filter (Phase 3) → Boosts: WifiController.kt (+15%), WifiService.dart (+15%)
   ↓
Re-rank → [WifiController.kt (score: 0.92), WifiService.dart (score: 0.87)]
   ↓
LLM receives ONLY logic files + STRICT prompt
   ↓
✅ Good answer: "WiFi configuration is handled in WifiController.kt via MethodChannel..."
```

## 📊 Expected Impact

### Retrieval Quality:
- ✅ **Localization files excluded** from retrieval results
- ✅ **Logic files prioritized** (15% score boost)
- ✅ **Reduced noise** in context (fewer irrelevant chunks)

### LLM Response Quality:
- ✅ **More accurate** answers (no fabrication)
- ✅ **Explicit gap reporting** ("⚠️ Không tìm thấy...")
- ✅ **Evidence-based** reasoning (cites exact files/methods)
- ✅ **No confusion** between localization and logic

### Performance:
- ✅ **Faster LLM processing** (less context to process)
- ✅ **Lower token costs** (removed irrelevant chunks)
- ✅ **Better precision** (top results are more relevant)

## 🧪 Testing Recommendations

### Test Cases:

1. **Test Localization File Filtering:**
   ```python
   # Query about WiFi
   # Expect: vi_text.dart NOT in results
   # Expect: WifiController.kt in top 3
   ```

2. **Test Logic File Boosting:**
   ```python
   # Query about camera
   # Expect: CameraService.kt boosted over generic files
   # Expect: "boosted": True in chunk metadata
   ```

3. **Test Gap Reporting:**
   ```python
   # Query about feature with incomplete context
   # Expect: LLM says "⚠️ Không tìm thấy..." instead of guessing
   ```

4. **Test Hard Constraints:**
   ```python
   # Query that retrieves ONLY localization files
   # Expect: LLM responds "⚠️ Chỉ có file text/localization, không chứa business logic"
   ```

## 🔄 Configuration Options

The chunk filter now accepts these parameters in `filter_chunks()`:

```python
filtered_results = chunk_filter.filter_chunks(
    chunks=all_results,
    domains=domains,
    should_filter_session=should_filter_session,
    enable_file_filtering=True,      # NEW: Enable/disable file path filtering
    boost_logic_files=True,          # NEW: Enable/disable logic file boosting
)
```

To **disable** file filtering (if needed for testing):
```python
filtered_results = chunk_filter.filter_chunks(
    chunks=all_results,
    domains=domains,
    should_filter_session=False,
    enable_file_filtering=False,  # Disable file filtering
    boost_logic_files=False,      # Disable boosting
)
```

## 📝 Next Steps (Optional Improvements)

1. **Add configuration to `.env`:**
   ```env
   # Chunk filtering settings
   ENABLE_FILE_FILTERING=true
   BOOST_LOGIC_FILES=true
   LOGIC_FILE_BOOST_FACTOR=1.15  # 15% boost
   ```

2. **Add metrics/logging:**
   ```python
   logger.info(
       "Chunk filtering stats: "
       f"total={len(chunks)}, "
       f"removed_non_logic={removed_non_logic}, "
       f"removed_session={removed_session}, "
       f"boosted={boosted_count}"
   )
   ```

3. **Add A/B testing:**
   - Compare responses with/without file filtering
   - Measure precision@k improvement
   - Track false positive rate (good files filtered out)

4. **Extend pattern lists:**
   - Add more localization patterns (e.g., `/lang/`, `strings.xml`)
   - Add more logic patterns (e.g., `/use_cases/`, `/domain/`)
   - Make patterns configurable per project

## 🎓 Key Takeaways

1. **Hard constraints in prompts** are more effective than soft suggestions
2. **File path filtering** is crucial for mobile app codebases (Flutter/Native)
3. **Score boosting** helps prioritize relevant results without losing recall
4. **Evidence-based prompting** prevents LLM hallucination
5. **Multi-phase filtering** (exclude + boost + re-rank) > single-phase filtering

---

## 📚 Files Modified

1. `app/core/prompts.py` - Updated MEMORIA_SYSTEM_PROMPT with hard constraints
2. `app/services/chunk_filter.py` - Added file filtering and logic boosting
3. `RETRIEVAL_QUALITY_IMPROVEMENTS.md` - This documentation (NEW)

## 🔗 Related Issues/PRs

- Fixes issue: Localization files appearing in top retrieval results
- Improves: LLM accuracy for cross-platform code tracing
- Enhances: RAG retrieval precision for Flutter/Native projects

---

**Author:** AI Assistant  
**Date:** 2026-02-09  
**Version:** 1.0
