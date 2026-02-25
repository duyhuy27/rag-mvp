#!/usr/bin/env python3
"""
Quick verification script for new features.
Tests basic functionality without requiring full dependencies.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_query_router():
    """Test QueryRouter basic functionality."""
    print("Testing QueryRouter...")
    try:
        # Test routing logic
        from app.services.query_router import QueryRouter
        
        router = QueryRouter()
        
        # Simple query
        decision = router.route("What is wifi?", has_graph=True)
        assert decision.pipeline in ["standard", "deep_search"]
        print(f"  ✅ Simple query routed to: {decision.pipeline}")
        
        # Complex query
        decision2 = router.route(
            "How does the flow trace from Flutter to Native bridge methodchannel?",
            has_graph=True
        )
        assert decision2.pipeline == "deep_search"
        print(f"  ✅ Complex query routed to: {decision2.pipeline}")
        
        return True
    except Exception as e:
        print(f"  ❌ QueryRouter test failed: {e}")
        return False

def test_answer_synthesizer():
    """Test AnswerSynthesizer basic functionality."""
    print("Testing AnswerSynthesizer...")
    try:
        from app.services.answer_synthesizer import AnswerSynthesizer
        
        synthesizer = AnswerSynthesizer()
        
        # Test normalization
        answer = "This is a test answer.\n\n\nWith extra whitespace."
        normalized = synthesizer.synthesize(answer)
        assert len(normalized) > 0
        assert "\n\n\n" not in normalized
        print(f"  ✅ Answer normalization works")
        
        return True
    except Exception as e:
        print(f"  ❌ AnswerSynthesizer test failed: {e}")
        return False

def test_context_gap_detector():
    """Test ContextGapDetector basic functionality."""
    print("Testing ContextGapDetector...")
    try:
        from app.services.context_gap_detector import ContextGapDetector
        
        detector = ContextGapDetector()
        
        # Test with empty context
        gaps = detector.detect_gaps(
            query="How does setWifi work?",
            context_chunks=[],
            graph_context={}
        )
        assert gaps["has_gaps"] == True
        assert len(gaps["clarification_questions"]) > 0
        print(f"  ✅ Gap detection works (detected {len(gaps['gap_types'])} gap types)")
        
        # Test with good context
        good_chunks = [{"payload": {"content": "setWifi method"}, "score": 0.9}]
        gaps2 = detector.detect_gaps(
            query="How does setWifi work?",
            context_chunks=good_chunks,
            graph_context={"has_graph_data": True}
        )
        print(f"  ✅ Gap detection with good context (has_gaps: {gaps2['has_gaps']})")
        
        return True
    except Exception as e:
        print(f"  ❌ ContextGapDetector test failed: {e}")
        return False

def test_gitlab_mr_parsing():
    """Test GitLab MR URL parsing."""
    print("Testing GitLab MR URL parsing...")
    try:
        from app.services.gitlab_service import GitLabService
        
        service = GitLabService()
        
        # Test URL parsing
        test_url = "https://gitlab.com/group/repo/-/merge_requests/123"
        project_path, mr_iid = service._parse_mr_url(test_url)
        assert project_path == "group/repo"
        assert mr_iid == 123
        print(f"  ✅ MR URL parsing works (project: {project_path}, MR: {mr_iid})")
        
        return True
    except Exception as e:
        print(f"  ❌ GitLab MR parsing test failed: {e}")
        return False

def test_schema_updates():
    """Test schema updates."""
    print("Testing schema updates...")
    try:
        from app.schemas.chat import ChatResponse
        
        # Test that new fields exist
        response = ChatResponse(
            answer="Test answer",
            sources=[],
            model="test-model",
            needs_clarification=True,
            clarification_questions=["Question 1"],
            context_gaps={"has_gaps": True}
        )
        assert response.needs_clarification == True
        assert len(response.clarification_questions) == 1
        print(f"  ✅ ChatResponse schema includes new fields")
        
        return True
    except Exception as e:
        print(f"  ❌ Schema test failed: {e}")
        return False

def main():
    """Run all verification tests."""
    print("=" * 60)
    print("VERIFICATION TESTS")
    print("=" * 60)
    print()
    
    tests = [
        test_query_router,
        test_answer_synthesizer,
        test_context_gap_detector,
        test_gitlab_mr_parsing,
        test_schema_updates,
    ]
    
    results = []
    for test in tests:
        try:
            result = test()
            results.append(result)
            print()
        except Exception as e:
            print(f"  ❌ Test crashed: {e}")
            results.append(False)
            print()
    
    print("=" * 60)
    print(f"RESULTS: {sum(results)}/{len(results)} tests passed")
    print("=" * 60)
    
    if all(results):
        print("✅ All verification tests passed!")
        return 0
    else:
        print("❌ Some tests failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())
