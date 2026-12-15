import json
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def test_corpus() -> None:
    submissions = {}
    with (DATA_DIR / "submissions.jsonl").open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            assert row["submission_id"] not in submissions
            submissions[row["submission_id"]] = row

    provenance = json.loads(
        (DATA_DIR / "submission_provenance.json").read_text(encoding="utf-8")
    )
    pairs = json.loads(
        (DATA_DIR / "labeled_pairs.json").read_text(encoding="utf-8")
    )
    by_id = {row["submission_id"]: row for row in provenance}

    assert len(submissions) >= 30
    assert len(by_id) == len(provenance)
    assert by_id.keys() == submissions.keys()
    assert len(pairs) >= 40

    family_splits: dict[str, set[str]] = {}
    for row in provenance:
        submission_id = row["submission_id"]
        assert (
            row["assignment_id"]
            == submissions[submission_id]["assignment_id"]
        )
        assert row["split"] in {"tuning", "evaluation"}
        family_splits.setdefault(row["family_id"], set()).add(row["split"])

        parent_id = row["source_submission_id"]
        if parent_id is not None:
            assert parent_id != submission_id
            assert by_id[parent_id]["family_id"] == row["family_id"]
            assert by_id[parent_id]["split"] == row["split"]

    assert all(len(splits) == 1 for splits in family_splits.values())

    seen = set()
    for pair in pairs:
        left_id = pair["submission_id"]
        right_id = pair["candidate_id"]
        left = by_id[left_id]
        right = by_id[right_id]
        key = tuple(sorted((left_id, right_id)))

        assert left_id != right_id
        assert key not in seen
        seen.add(key)
        assert left["split"] == right["split"] == pair["split"]
        assert left["assignment_id"] == right["assignment_id"]
        assert (
            submissions[left_id]["student_id"]
            != submissions[right_id]["student_id"]
        )
        assert pair["derivation_relation"] == (
            left["family_id"] == right["family_id"]
        )
        if pair["template_only"]:
            assert not pair["derivation_relation"]
            assert "template_only" in (left["variant"], right["variant"])
            assert submissions[left_id]["template_id"] is not None
            assert (
                submissions[left_id]["template_id"]
                == submissions[right_id]["template_id"]
            )

    assert sum(pair["template_only"] for pair in pairs) >= 5
    assert {pair["split"] for pair in pairs} == {"tuning", "evaluation"}
