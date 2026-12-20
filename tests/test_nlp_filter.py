import json

import pytest

from src.data_pipeline.nlp_filter import load_social_data, filter_relevant_reports


def test_load_social_data_reads_a_json_list(tmp_path):
    path = tmp_path / "reports.json"
    path.write_text(json.dumps([{"text": "flood in the city", "id": 1}]))
    assert load_social_data(str(path)) == [{"text": "flood in the city", "id": 1}]


def test_load_social_data_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_social_data("data/raw/crowdsourced/does-not-exist.json")


def test_load_social_data_rejects_non_list(tmp_path):
    path = tmp_path / "reports.json"
    path.write_text(json.dumps({"text": "not a list"}))
    with pytest.raises(ValueError):
        load_social_data(str(path))


def test_filter_relevant_reports_empty():
    assert filter_relevant_reports([]) == []


def test_filter_relevant_reports_with_keywords():
    reports = [
        {"text": "flood in the city", "id": 1},
        {"text": "weather is nice", "id": 2},
    ]
    result = filter_relevant_reports(reports, keywords=["flood"])
    assert [r["id"] for r in result] == [1]


def test_filter_relevant_reports_default_keywords():
    reports = [
        {"text": "earthquake detected", "id": 1},
        {"text": "morning coffee", "id": 2},
    ]
    result = filter_relevant_reports(reports)
    assert [r["id"] for r in result] == [1]


def test_filter_relevant_reports_matches_whole_words_only():
    reports = [
        {"text": "new floodlights at the stadium", "id": 1},
        {"text": "Flood water rising", "id": 2},
    ]
    result = filter_relevant_reports(reports, keywords=["flood"])
    assert [r["id"] for r in result] == [2]


if __name__ == "__main__":
    pytest.main([__file__])
