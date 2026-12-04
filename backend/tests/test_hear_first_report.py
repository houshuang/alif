import json

from scripts.hear_first_report import classify, report


def test_audio_only_wins_over_audio_first():
    assert classify({"version": 1, "exclusions": ["audio_first", "audio_only"]}) == "audio_only"
    assert classify(json.dumps({"exclusions": ["audio_first", "assistance"]})) == "heard_then_read"
    assert classify(None) == "read_only"
    assert classify("not json") == "read_only"


def test_report_counts_understood_from_audio_alone():
    rows = [
        ("2026-12-05", "understood", {"exclusions": ["audio_first", "audio_only"]}),
        ("2026-12-05", "partial", {"exclusions": ["audio_first"]}),
        ("2026-12-05", "understood", None),
    ]
    out = report(rows)
    assert out["by_group"]["audio_only"]["understood"] == 1
    assert out["by_day"]["2026-12-05"]["heard_then_read"] == 1
