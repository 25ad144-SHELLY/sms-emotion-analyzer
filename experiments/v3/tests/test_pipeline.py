"""The dataset checks and the training steps, on messages made up here. The results say nothing about a real model."""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from backend.app import config  # noqa: E402
from backend.app.service import EmotionService  # noqa: E402
from experiments.v3 import dataset, pipeline  # noqa: E402
from experiments.v3.annotation import annotate_local, build_more_sheets, review_ai_annotations  # noqa: E402
from experiments.v3.labels import EMOTION_ORDER  # noqa: E402

CUE = {"sadness": "lonely crying", "joy": "happy wonderful", "love": "darling sweetheart", "anger": "furious hate",
       "fear": "scared nervous", "surprise": "amazed unexpected", "neutral": "meeting schedule"}
FLOORS = {"train": 10, "validation": 3, "test": 3}
SOURCE = {"citation": "made up", "acquired": "today", "method": "typed", "permission": "own work", "license": "none needed",
          "sender_groups": "recorded", "permitted_uses": ["annotation", "storage", "training", "evaluation"]}
PROVENANCE = {"sources": {"test": SOURCE}, "annotators": {
    f"annotator_{n}": {"independent": True, "ai_assisted": False} for n in (1, 2)}}


def messages(per_emotion=30):
    words = random.Random(1)
    for emotion in EMOTION_ORDER:
        for _ in range(per_emotion):
            other = " ".join("".join(words.choices("bcdfghklmnprstvw", k=1) + words.choices("aeiou", k=1) + words.choices("lmnrst", k=2))
                             for _ in range(6))
            yield emotion, f"{words.choice(CUE[emotion].split())} {other}!!!"


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "key.csv"
    path.write_text("id,nus_id,split\nsms0001,111,locked\nsms0002,222,dev\n")
    return path


def batch(folder, first, second=None, log=(), groups=None):
    """A folder as the annotators leave it."""
    folder.mkdir()
    for n, rows in ((1, first), (2, second or first)):
        pd.DataFrame(rows, columns=["id", "text", "label", "note"]).to_csv(
            folder / f"sheet_annotator_{n}.csv", index=False, encoding="utf-8-sig")
    if log:
        with (folder / "adjudication.csv").open("w", newline="") as f:
            csv.writer(f).writerows([dataset.ADJUDICATION_COLUMNS, *log])
    if groups:
        pd.DataFrame(groups, columns=["id", "nus_id", "sender_group"]).to_csv(folder / "groups.csv", index=False)
    return folder


@pytest.fixture
def folder(tmp_path):
    """A complete made-up dataset from two batches: 210 messages, two per sender, one of them adjudicated and one left unclear."""
    found = [(f"m{i:03d}", text, emotion) for i, (emotion, text) in enumerate(messages())]
    first = [(i, t, e, "") for i, t, e in found] + [("x1", "who knows", "unclear", "")]
    second = [(i, t, "joy" if i == "m000" else e, "") for i, t, e in found] + [("x1", "who knows", "unclear", "")]
    groups = [(r[0], f"c{i}", str(i // 2)) for i, r in enumerate(first)]
    # The middle is odd, so one sender has a message in each batch.
    parts = [batch(tmp_path / "batch1", first[:105], second[:105], [["m000", "sadness", "joy", "sadness", "says so"]], groups[:105]),
             batch(tmp_path / "batch2", first[105:], second[105:],
                   [["x1", "unclear", "unclear", "unclear", "cannot be settled"]], groups[105:])]
    rows, log = dataset.build(parts, "test")
    dataset.write(tmp_path / "dataset.csv", [*dataset.COLUMNS, dataset.GROUP, dataset.CORPUS_ID], rows)
    dataset.write(tmp_path / "adjudication.csv", dataset.ADJUDICATION_COLUMNS, log)
    (tmp_path / "provenance.json").write_text(json.dumps(PROVENANCE))
    return tmp_path


def change(folder, edit):
    path = folder / "dataset.csv"
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig").set_index("message_id", drop=False)
    edit(df)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def problems(folder, key, floors=FLOORS):
    with pytest.raises(dataset.DatasetError) as caught:
        dataset.check(folder, floors, key)
    return str(caught.value)


def test_a_complete_dataset_passes(folder, key):
    rows = dataset.check(folder, FLOORS, key)
    assert len(rows) == 210 and "x1" not in {r["message_id"] for r in rows}
    senders = {}
    for r in rows:
        assert senders.setdefault(r["sender_group"], r["split"]) == r["split"]
    counts = dataset.split_counts(rows)
    assert all(18 <= counts["train"][e] <= 24 for e in EMOTION_ORDER)


@pytest.mark.parametrize(("edit", "problem"), [
    (lambda d: d.__setitem__("annotator_2", ""), "needs a valid label from both annotators"),
    (lambda d: d.loc.__setitem__(("m000", "final_label"), "joy"), "do not support"),
    (lambda d: d.loc.__setitem__(("x1", "final_label"), "neutral"), "x1 has a final label that"),
    (lambda d: d.loc.__setitem__(("m005", "split"), ""), "m005 needs a split"),
    (lambda d: d.loc.__setitem__(("m005", "sender_group"), ""), "m005 needs a sender_group"),
    (lambda d: d.loc.__setitem__(("m005", "message_id"), "m004"), "m004 appears 2 times"),
    (lambda d: d.loc.__setitem__(("m005", "message_id"), "sms0001"), "sms0001 belongs to the locked"),
    (lambda d: d.loc.__setitem__(("m005", "nus_id"), "111"), "m005 belongs to the locked"),
    (lambda d: d.loc.__setitem__(("m005", "source"), "found online"), "'found online' needs citation"),
    (lambda d: d.loc.__setitem__(("m005", "message"), d.loc["m009", "message"].upper()), "are the same message"),
    (lambda d: d.loc.__setitem__((["m002", "m003"], "split"), ["train", "test"]), "share a sender"),
])
def test_a_broken_dataset_is_refused(folder, key, edit, problem):
    change(folder, edit)
    found = problems(folder, key)
    assert problem in found
    assert "!!!" not in found, "a message text was repeated"


@pytest.mark.parametrize("about", [{}, {"independent": True}, {"independent": True, "ai_assisted": True}])
def test_ai_assisted_or_undeclared_annotators_are_refused(folder, key, about):
    record = PROVENANCE | {"annotators": PROVENANCE["annotators"] | {"annotator_1": about}}
    (folder / "provenance.json").write_text(json.dumps(record))
    assert "annotator_1 worked independently and without AI assistance" in problems(folder, key)


def test_small_classes_and_a_missing_key_are_refused(folder, key):
    assert "surprise messages and needs at least 50" in problems(folder, key, dataset.FLOORS)
    assert "nowhere.csv does not exist" in problems(folder, folder / "nowhere.csv")


def test_near_duplicates_stay_together():
    rows = [{"message": m, "source": "s"} for m in
            ("I will see you at the station tomorrow morning ok", "I will see you at the station tomorrow morning ok!!", "Nothing like it")]
    a, b, c = dataset.linked(rows)
    assert a == b != c


def test_disagreements_are_never_settled_by_the_code(tmp_path):
    folder = batch(tmp_path / "b", [("1", "fine", "joy", ""), ("2", "hmm", "unclear", "")],
                   [("1", "fine", "neutral", ""), ("2", "hmm", "unclear", "")])
    with pytest.raises(dataset.DatasetError, match="1 needs adjudication\n- 2 needs adjudication"):
        dataset.build([folder], "test")


def test_copies_with_different_emotions_and_private_messages_are_left_out(tmp_path):
    one = batch(tmp_path / "a", [("1", "ok then", "joy", ""), ("3", "bye", "neutral", ""), ("5", "call Sam", "neutral", "personal")])
    two = batch(tmp_path / "b", [("2", "OK then!", "neutral", ""), ("4", "Bye", "neutral", "")])
    assert [r["message_id"] for r in dataset.build([one, two], "test")[0]] == ["3"]


def test_batches_that_share_messages_are_refused(tmp_path):
    one = batch(tmp_path / "a", [("1", "hello", "joy", "")], groups=[("1", "c7", "1")])
    two = batch(tmp_path / "b", [("1", "other", "joy", ""), ("2", "hello", "joy", "")], groups=[("1", "c8", "1"), ("2", "c7", "1")])
    with pytest.raises(dataset.DatasetError, match="1 is in more than one batch\n- corpus message c7 is in the batches 2 times"):
        dataset.build([one, two], "test")


def test_train_evaluate_release_and_serve(folder, key, monkeypatch):
    rows = dataset.check(folder, FLOORS, key)
    run, target = folder / "run", folder / "models" / "v3"
    report = pipeline.train(rows, run)
    train_texts = " ".join(pipeline.part(rows, "train")[0]).lower()
    extractor = pipeline.load(run)[1]
    assert all(term in train_texts for term in dict(extractor.transformer_list)["char"].vocabulary_), "features from another split"
    with pytest.raises(SystemExit, match="Evaluate the model"):
        pipeline.release(run, target)
    test = pipeline.evaluate(rows, run)
    assert set(test["per_emotion"]) == set(EMOTION_ORDER) and np.sum(test["confusion_matrix"]) == test["messages"]
    assert "Class imbalance" in (run / "report.md").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="already been used"):
        pipeline.evaluate(rows, run)
    with pytest.raises(SystemExit, match="already exists"):
        pipeline.train(rows, run)

    printed = pipeline.release(run, target)
    assert all(sha256 in printed for sha256 in report["sha256"].values())
    monkeypatch.setitem(config.MODELS, "v3", {f"v3/{n}": s for n, s in report["sha256"].items()})
    monkeypatch.setitem(config.MARGIN_THRESHOLDS, "v3", report["threshold"])
    service = EmotionService(config.Settings(model="v3", models_dir=target.parent))
    assert service.emotions == list(EMOTION_ORDER) and service.threshold == report["threshold"]
    texts, _ = pipeline.part(rows, "test")
    expected = pipeline.load(run)[2].decision_function(extractor.transform(texts))
    raw = [r["message"] for r in rows if r["split"] == "test"]
    for text, scores in zip(raw, expected, strict=True):
        assert list(service.predict(text)["scores"].values()) == pytest.approx(list(scores), abs=1e-9)


def test_a_changed_candidate_is_refused(folder, key):
    rows = dataset.check(folder, FLOORS, key)
    pipeline.train(rows, folder / "run")
    with (folder / "run" / pipeline.FILES[1]).open("ab") as f:
        f.write(b"x")
    with pytest.raises(SystemExit, match="changed after training"):
        pipeline.evaluate(rows, folder / "run")


def test_threshold():
    margin = np.array([3.0, 2.0, 1.0, 1.0, 0.5])
    assert pipeline.choose_threshold(margin, np.array([True, True, True, False, True])) == 2.0
    assert pipeline.choose_threshold(margin, np.ones(5, dtype=bool)) == 0.5
    with pytest.raises(SystemExit):
        pipeline.choose_threshold(margin, np.zeros(5, dtype=bool))


def test_the_real_state_is_refused():
    """The AI-assisted review must never be enough. Change this test once V3's independent dataset exists."""
    if (dataset.DATA / "dataset.csv").exists():
        pytest.skip("There is a dataset now.")
    with pytest.raises(dataset.DatasetError, match=r"dataset\.csv does not exist"):
        dataset.check()
    assert review_ai_annotations.REVIEW_STATE_FILE not in annotate_local.ANNOTATOR_FILES.values()


REVIEW = pd.DataFrame(columns=["nus_id", "action", "find"])
KEY = pd.DataFrame({"id": ["sms1", "sms2"], "nus_id": ["0", "1"], "split": ["locked", "dev"]})


@pytest.fixture
def corpus(tmp_path):
    """56 made-up messages by 8 senders, and copies of the locked message 0 and the development message 1 by others."""
    texts = [t.replace("!!!", " never") for _, t in messages(8)]  # each has a cue word
    entries = [(str(i), t, i % 8) for i, t in enumerate(texts)] + [
        ("near0", texts[0] + " yes", 3), ("near1", texts[1] + " yes", 4), ("same1", texts[1].upper(), 5)]
    entry = ('<message id="{}"><text>{}</text><source><userProfile><userID>{}</userID><age>26-30</age></userProfile></source>'
             '<messageProfile type="send"/></message>')
    path = tmp_path / "corpus.xml"
    path.write_text("<c>" + "".join(entry.format(*e) for e in entries) + "</c>", encoding="utf-8")
    return path


def test_more_sheets_leave_out_known_messages_their_copies_and_locked_senders(corpus):
    pick, dev = build_more_sheets.choose(corpus, KEY, REVIEW, 47, 30, 42)  # all that may be chosen; the content filter removes one more
    assert not {"0", "1", "near0", "near1", "same1"} & set(pick["nus_id"]) and "0" not in set(pick["user"])
    assert dev["sender_group"].tolist() == pick.loc[pick["user"] == "1", "sender_group"].unique().tolist()
    with pytest.raises(SystemExit, match="Only 47 messages"):
        build_more_sheets.choose(corpus, KEY, REVIEW, 1_000_000, 30, 42)


def test_an_older_message_with_the_same_id_does_not_change_who_is_locked(corpus):
    old = ('<message id="0"><text>an older one</text><source><userProfile><userID>1</userID><age>unknown</age></userProfile>'
           '</source><messageProfile type="unknown"/></message></c>')
    corpus.write_text(corpus.read_text(encoding="utf-8").replace("</c>", old), encoding="utf-8")
    pick, dev = build_more_sheets.choose(corpus, KEY, REVIEW, 47, 30, 42)
    assert "1" in set(pick["user"]) and len(dev) == 1


def test_a_different_corpus_is_refused(corpus):
    with pytest.raises(SystemExit, match="1 known messages are not in this file"):
        build_more_sheets.choose(corpus, KEY, REVIEW, 10, 30, 42, used={"elsewhere"})


def test_later_batches_share_no_message_but_keep_the_sender_numbers(corpus, tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    KEY.to_csv(tmp_path / "key.csv", index=False)
    monkeypatch.setattr(dataset, "DATA", data)
    monkeypatch.setattr(build_more_sheets, "KEY", tmp_path / "key.csv")
    monkeypatch.setattr(build_more_sheets, "install_test_lock", lambda: None)

    def run(folder):
        monkeypatch.setattr(sys, "argv", ["x", str(corpus), str(folder), "--count", "20"])
        build_more_sheets.main()
        return pd.read_csv(folder / "groups.csv", dtype=str)

    one, two = run(data / "batch1"), run(data / "batch2")
    assert len(one) == len(two) == 20 and not set(one["nus_id"]) & set(two["nus_id"]) and not set(one["id"]) & set(two["id"])
    senders = pd.concat([one, two]).assign(user=lambda d: d["nus_id"].astype(int) % 8)
    assert senders.groupby("user")["sender_group"].nunique().eq(1).all()
    first, second = ((data / "batch1" / f"sheet_annotator_{n}.csv").read_bytes() for n in (1, 2))
    assert first == second and b"nus_id" not in first
    with pytest.raises(SystemExit, match="already exists"):
        run(data / "batch1")
    with pytest.raises(SystemExit, match="must be directly in"):
        run(tmp_path / "batch3")
    (data / "batch1" / "groups.csv").unlink()
    with pytest.raises(SystemExit, match="batch1 has no complete groups.csv"):
        run(data / "batch3")
