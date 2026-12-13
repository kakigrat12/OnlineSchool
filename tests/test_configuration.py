import json

import pytest

from onlineschool.configuration import build_application


@pytest.fixture
def config_path(tmp_path, submission_input):
    source_path = tmp_path / "submissions.jsonl"
    source_path.write_text(
        submission_input.model_dump_json(),
        encoding="utf-8",
    )

    config = {
        "repository": "memory",
        "source": {
            "type": "jsonl",
            "path": "submissions.jsonl",
        },
        "analyzers": ["template"],
    }

    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")

    return path


def test_build_application(config_path):
    app = build_application(config_path)

    assert app.analyzer_ids == ("template",)

    result = app.adapter.import_source(app.source)

    assert result["accepted"] == ["sub-001"]
    assert result["errors"] == []


@pytest.mark.parametrize(
    "changes",
    [
        {"repository": "unknown"},
        {"analyzers": ["unknown"]},
        {"analyzers": ["length", "length"]},
        {"analyzers": []},
        {"source": {"type": "unknown", "path": "submissions.jsonl"}},
        {"source": {"type": "jsonl", "path": "missing.jsonl"}},
    ],
)
def test_invalid_configuration(config_path, changes):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config.update(changes)

    config_path.write_text(json.dumps(config), encoding="utf-8")

    with pytest.raises(ValueError):
        build_application(config_path)