#!/usr/bin/env python3
"""Offline publisher integration tests. Never calls Cloudflare or live feeds."""
import importlib.util
from contextlib import redirect_stdout
from io import StringIO
import json
from copy import deepcopy
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
from unittest.mock import patch

module_path = Path(__file__).resolve().parent / "publish_daily.py"
spec = importlib.util.spec_from_file_location("autopub", module_path)
pub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pub)

NOW = datetime(2026, 11, 13, 0, 0, tzinfo=timezone.utc)
FEED = b"""<rss><channel>
<item>
<title>OpenAI announces an AI agent model update</title>
<link>https://openai.com/news/agent-update</link>
<pubDate>Thu, 12 Nov 2026 09:00:00 +0000</pubDate>
<description>OpenAI has announced a new model update for AI agent developers, including new documentation for using it safely in coding workflows.</description>
</item>
</channel></rss>"""
PAGE = b"""<html><main><h1>OpenAI announces an AI agent model update</h1>
<p>OpenAI has announced a new model update for AI agent developers, including new documentation for using it safely in coding workflows.</p>
<p>Developers can read the official documents to confirm the functionality, security limitations, and supported usage scenarios.</p>
<p>The availability, price, and performance of this model depend on the official product documentation and have not been independently tested.</p>
</main></html>"""
DRAFT = {
    "title": "AIエージェントの新しいモデルは開発の現場をどう変えるのか",
    "summary": "OpenAIの公式発表によると、AIエージェントを開発する人向けに新しいモデルの更新情報が公開されました。対応機能や条件は公式の資料を確認する必要があり、性能について独立した検証はまだ行われていません。",
    "technical": [
        "公式資料にはAIエージェントの開発者を対象とした新しいモデルの更新情報が含まれています。実際に利用する前には、対応範囲と利用上の制約を公式ドキュメントで確認する必要があります。",
        "モデルの動作条件や性能について、公開された概要のみをもとに具体的な業務成果を断定することはできません。本紙は発表内容を紹介するものであり、独自の性能測定を行ったものではありません。",
    ],
    "whyItMatters": "AIエージェントを活用する開発者にとって、新しい選択肢の詳細を確認するきっかけとなります。",
    "evidenceIds": ["E1", "E2"],
    "visualPrompt": "A cinematic editorial conceptual image of abstract software agents represented as connected translucent nodes, no logos or text.",
}

def fake_fetch(url, hosts, *args, **kwargs):
    return FEED if url.endswith("rss.xml") else PAGE

def fake_image(*args):
    return b"\xff\xd8\xff" + b"\x00" * 18000

def test_fact_first():
    candidate = {"source": "OpenAI", "url": "https://openai.com/news/agent-update",
                 "title": "An AI agent model update", "date": "2026-11-12"}
    evidence = {"E1": "OpenAI released an AI model update for agent developers.",
                "E2": "Developers should consult official documentation before relying on performance.",
                "E3": "Unrelated navigation or a different product has 999% performance."}
    selection = {"evidenceIds": ["E1", "E2"]}
    raw = deepcopy(DRAFT)
    raw["technicalExplanation"], raw["technicalScope"] = raw.pop("technical")
    accepted = {"accept": True, "issues": []}
    with patch.object(pub, "text_ai", side_effect=[selection, raw, accepted]) as model:
        assert pub.editorial_draft("a", "secret", candidate, evidence) == DRAFT
        assert model.call_count == 3
        selection_system = model.call_args_list[0].args[2]
        selection_user = model.call_args_list[0].args[3]
        assert "Prefer 4 to 6" in selection_system
        assert "Use fewer if only fewer are relevant" in selection_system
        assert "never pad with unrelated evidence" in selection_system
        assert "Six is the hard maximum" in selection_system
        assert '{"evidenceIds":["E1","E2"]}' not in selection_user
        draft_system = model.call_args_list[1].args[2]
        assert "各65文字以上が必須" in draft_system
        assert "新しい事実を追加しない" in draft_system
        generated = model.call_args_list[1].args[3]
        assert generated.count("必須65〜") == 3
        assert generated.count("目標100〜160文字") == 3
        assert evidence["E1"] in generated and evidence["E2"] in generated
        assert evidence["E3"] not in generated and candidate["date"] not in generated
        reviewed = model.call_args_list[2].args[3]
        assert evidence["E3"] in reviewed and "citedEvidence" in reviewed
        assert "return accept=false and a nonempty issues array" in reviewed
        assert all(code in reviewed for code in pub.REVIEW_ISSUE_CODES)
        assert "主語・対象・条件・因果関係" in draft_system
        assert "uncertain" in reviewed
        assert "do not output analysis" in model.call_args_list[2].args[2]
        assert "換算や推計" in draft_system

    def rejected(responses, calls, reason):
        with patch.object(pub, "text_ai", side_effect=responses) as model:
            try:
                pub.editorial_draft("a", "secret", candidate, evidence)
            except ValueError as err:
                assert str(err) == reason, str(err)
            else:
                raise AssertionError("Invalid article passed")
            assert model.call_count == calls, model.call_count

    for ids in ([], ["E1"], ["E1", "E1"], ["E1", "E9"], ["E1", {}]):
        rejected([{"evidenceIds": ids}], 1, "Invalid fact selection")
    rejected([{"evidenceIds": ["E1", "E2"], "facts": ["invented"]}], 1, "Invalid fact selection")
    rejected([pub.ModelJSONError("Model did not return JSON")], 1, "Model did not return JSON")
    rejected([selection, pub.ModelJSONError("Model did not return JSON")], 2, "Model did not return JSON")
    rejected([selection, dict(raw, technicalScope="短い文")], 2, "Invalid technical paragraph")
    # Reproduce the structural failure classes from run #24 without live API calls.
    for length in (61, 59, 57, 64):
        rejected([selection, dict(raw, technicalScope="文" * length)], 2, "Invalid technical paragraph")
    for length in (60, 64):
        rejected([selection, dict(raw, summary="文" * length)], 2, "Invalid editorial field: summary")
    assert pub.validate_draft(dict(deepcopy(DRAFT), summary="文" * 65,
                                  technical=[DRAFT["technical"][0], "文" * 65]), evidence)
    rich_evidence = dict(evidence, E4="The feature is available to developers.",
                         E5="Official documentation describes its supported workflows.")
    with patch.object(pub, "text_ai", return_value={"evidenceIds": ["E1", "E2", "E4", "E5"]}) as model:
        assert set(pub.select_source_facts("a", "secret", rich_evidence)) == {"E1", "E2", "E4", "E5"}
        assert model.call_count == 1
    rejected([selection, dict(raw, evidenceIds=["E1", "E3"])], 2, "No traceable fact support")
    rejected([selection, dict(raw, evidenceIds=["E1", "E1"])], 2, "No traceable fact support")
    rejected([selection, dict(raw, summary=raw["summary"] + "性能は999%向上した。")],
             2, "Unsupported number or performance claim in draft")
    rejected([selection, raw, {"accept": True}], 3, "Fact-check review rejected the draft")
    rejected([selection, raw, {"accept": False, "issues": ["Unsubstantiated"]}],
             3, "Fact-check review rejected the draft")
    rejected([selection, raw, pub.ModelJSONError("Truncated model completion")], 3,
             "Truncated model completion")
    for verdict in ({"accept": False, "issues": ["review_failed"]},
                    {"accept": False, "issues": []},
                    {"accept": "true", "issues": []},
                    {"accept": True, "issues": ["review_failed"]}):
        rejected([selection, raw, verdict], 3, "Fact-check review rejected the draft")
    with patch.object(pub, "text_ai") as model:
        try:
            pub.editorial_draft("a", "secret", candidate, {"E1": evidence["E1"]})
        except ValueError as err:
            assert str(err) == "Insufficient first-party evidence"
        else:
            raise AssertionError("Insufficient evidence passed")
        assert model.call_count == 0
    print("FACT_FIRST_TEST_OK: exact evidence, three-call ceiling, strict review, fail-closed")


def test_model_json_recovery():
    assert pub.parse_model_json('{"ok":true}') == {"ok": True}
    assert pub.parse_model_json(chr(96)*3 + 'json\n{"ok":true}\n' + chr(96)*3) == {"ok": True}
    for invalid in ('{"ok":', 'prefix {"ok":true}', '{"ok":true} trailing',
                    '{"ok":true,"ok":false}', '{"ok":NaN}', '[]',
                    '{"ok":true} {"ok":false}'):
        try:
            pub.parse_model_json(invalid)
        except pub.ModelJSONError:
            pass
        else:
            raise AssertionError("Malformed JSON accepted")
    with patch.object(pub, "api_request", return_value={
            "choices": [{"finish_reason": "length", "message": {"content": '{"ok":true}'}}]}):
        try:
            pub.text_ai("a", "secret", "system", "user")
        except pub.ModelJSONError:
            pass
        else:
            raise AssertionError("Truncated completion accepted")
    print("JSON_STRICT_TEST_OK: strict parsing, truncation rejected")


def test_safe_editorial_diagnostics():
    secret = "PRIVATE_SENTINEL_DO_NOT_LOG"
    evidence = {"E1": "First official source sentence.", "E2": "Second official source sentence."}
    cases = [
        ("title", secret[:5], "title", "too_short", "5", 12, 85),
        ("summary", secret * 20, "summary", "too_long", str(len(secret * 20)), 65, 340),
        ("whyItMatters", {"secret": secret}, "whyItMatters", "not_string", "unavailable", 30, 290),
        ("technical", [secret, DRAFT["technical"][1]], "technicalExplanation", "too_short", str(len(secret)), 65, 550),
        ("technical", [DRAFT["technical"][0], secret * 30], "technicalScope", "too_long", str(len(secret * 30)), 65, 550),
    ]
    for key, value, field, reason, actual, minimum, maximum in cases:
        output = StringIO()
        with redirect_stdout(output):
            try:
                pub.validate_draft(dict(deepcopy(DRAFT), **{key: value}), evidence)
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid draft passed")
        expected = (f"EDITORIAL_DIAGNOSTIC: field={field} reason={reason} "
                    f"actual_chars={actual} min_chars={minimum} max_chars={maximum}")
        assert expected in output.getvalue(), output.getvalue()
        assert secret not in output.getvalue()

    output = StringIO()
    with redirect_stdout(output):
        pub.log_length_failure(secret, secret, 1, 2)
        pub.log_completion_usage({"choices": [{"finish_reason": secret}],
                                  "usage": {"prompt_tokens": secret, "completion_tokens": True,
                                            "total_tokens": -1, secret: 10}})
        pub.log_completion_usage({"choices": [{"finish_reason": "length"}],
                                  "usage": {"prompt_tokens": 500, "completion_tokens": 1800,
                                            "total_tokens": 2300}})
        pub.log_completion_usage({"choices": {"malformed": secret}, "usage": None})
    logged = output.getvalue()
    assert secret not in logged
    assert "finish=unavailable usage=unavailable" in logged
    assert "finish=length prompt_tokens=500 completion_tokens=1800 total_tokens=2300" in logged
    assert "completion_tokens=True" not in logged

    candidate = {"source": "OpenAI"}
    selection = {"evidenceIds": ["E1", "E2"]}
    raw = deepcopy(DRAFT)
    raw["technicalExplanation"], raw["technicalScope"] = raw.pop("technical")
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "text_ai", side_effect=[
        selection, raw, {"accept": True, "issues": []}
    ]) as model:
        assert pub.editorial_draft("a", secret, candidate, evidence) == DRAFT
        assert model.call_count == 3
    markers = ["AI_PHASE: fact_selection", "FACT_SELECTION_OK:", "AI_PHASE: draft_generation",
               "DRAFT_VALIDATION_OK", "AI_PHASE: fact_review", "FACT_REVIEW_OK"]
    logged = output.getvalue()
    assert all(marker in logged for marker in markers)
    assert [logged.index(marker) for marker in markers] == sorted(logged.index(marker) for marker in markers)
    assert secret not in logged
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "text_ai", side_effect=[
        selection, dict(raw, visualPrompt=secret)
    ]) as model:
        try:
            pub.editorial_draft("a", secret, candidate, evidence)
        except ValueError as err:
            assert str(err) == "No story-specific safe image prompt"
        else:
            raise AssertionError("Invalid visual prompt passed")
        assert model.call_count == 2
    assert "field=visualPrompt reason=too_short" in output.getvalue()
    assert "FACT_REVIEW_OK" not in output.getvalue()
    assert secret not in output.getvalue()
    print("DIAGNOSTICS_TEST_OK: safe field lengths, usage counters, phase markers, unchanged rejection")


def test_selection_and_numeric_diagnostics():
    secret = "DO_NOT_LOG_PRIVATE_MODEL_OUTPUT"
    evidence = {"E1": "First official sentence.", "E2": "Second official sentence.",
                "E3": "First official sentence."}
    cases = [
        ({"evidenceIds": ["E1", "E2"], secret: secret}, "invalid_keys"),
        ({"evidenceIds": secret}, "not_array"),
        ({"evidenceIds": []}, "invalid_count"),
        ({"evidenceIds": ["E1"] * 7}, "invalid_count"),
        ({"evidenceIds": ["E1", {"private": secret}]}, "non_string_id"),
        ({"evidenceIds": ["E1", "E1"]}, "duplicate_id"),
        ({"evidenceIds": ["E1", secret]}, "unknown_id"),
        ({"evidenceIds": ["E1", "E3"]}, "duplicate_source_text"),
    ]
    for response, reason in cases:
        output = StringIO()
        with redirect_stdout(output), patch.object(pub, "text_ai", return_value=response) as model:
            try:
                pub.select_source_facts("a", secret, evidence)
            except ValueError as err:
                assert str(err) == "Invalid fact selection"
            else:
                raise AssertionError("Invalid selection accepted")
            assert model.call_count == 1
        assert "SELECTION_DIAGNOSTIC: reason=" + reason in output.getvalue()
        assert secret not in output.getvalue()
    assert pub.selection_failure_reason({"evidenceIds": ["E1", "E2"]}, evidence) is None
    for ids, direction in (([], "too_few"), (["E1"], "too_few"), (["E1"] * 7, "too_many")):
        output = StringIO()
        with redirect_stdout(output), patch.object(pub, "text_ai", return_value={"evidenceIds": ids}):
            try:
                pub.select_source_facts("a", secret, evidence)
            except ValueError as err:
                assert str(err) == "Invalid fact selection"
            else:
                raise AssertionError("Invalid count accepted")
        assert f"direction={direction} selected_count={len(ids)} available_count=3" in output.getvalue()

    output = StringIO()
    draft = deepcopy(DRAFT)
    draft["summary"] += "性能は987654%向上。" + secret
    with redirect_stdout(output):
        try:
            pub.validate_draft(draft, evidence)
        except ValueError as err:
            assert str(err) == "Unsupported number or performance claim in draft"
        else:
            raise AssertionError("Unsupported numeric claim accepted")
    assert "NUMERIC_DIAGNOSTIC: unsupported_distinct_count=1" in output.getvalue()
    assert "987654" not in output.getvalue() and secret not in output.getvalue()
    print("SELECTION_NUMERIC_TEST_OK: controlled rejection labels and numeric count only")


def test_review_rejection_diagnostics():
    secret = "PRIVATE_REVIEW_OUTPUT_DO_NOT_LOG"
    evidence = {"E1": "First official sentence.", "E2": "Second official sentence."}
    candidate = {"source": "OpenAI"}
    raw = deepcopy(DRAFT)
    raw["technicalExplanation"], raw["technicalScope"] = raw.pop("technical")
    selection = {"evidenceIds": ["E1", "E2"]}
    cases = [
        ({"accept": False, "issues": ["unsupported_claim"]}, "reason=model_rejected categories=unsupported_claim"),
        ({"accept": False, "issues": ["uncertain", "contradiction", "missing_qualification"]},
         "reason=model_rejected categories=contradiction,missing_qualification,uncertain"),
        ({"accept": False, "issues": ["review_failed"]}, "reason=model_rejected categories=review_failed"),
        ({"accept": False, "issues": ["unsupported_claim", secret]}, "reason=invalid_verdict categories=unavailable"),
        ({"accept": False, "issues": []}, "reason=invalid_verdict categories=unavailable"),
        ({"accept": True, "issues": ["uncertain"]}, "reason=invalid_verdict categories=unavailable"),
        ({"accept": "true", "issues": []}, "reason=invalid_verdict categories=unavailable"),
        ({"accept": False, "issues": [{"private": secret}]}, "reason=invalid_verdict categories=unavailable"),
        ({"accept": True}, "reason=invalid_verdict categories=unavailable"),
    ]
    for verdict, expected in cases:
        output = StringIO()
        with redirect_stdout(output), patch.object(pub, "text_ai", side_effect=[selection, raw, verdict]) as model:
            try:
                pub.editorial_draft("a", secret, candidate, evidence)
            except ValueError as err:
                assert str(err) == "Fact-check review rejected the draft"
            else:
                raise AssertionError("Rejected verdict was accepted")
            assert model.call_count == 3
        logged = output.getvalue()
        assert "REVIEW_DIAGNOSTIC: " + expected in logged
        assert secret not in logged and "FACT_REVIEW_OK" not in logged
    print("REVIEW_REJECTION_TEST_OK: bounded reason codes, malformed rejection, no raw output")


def test_numeric_prompt_and_cited_only_validation():
    secret = "PRIVATE_NUMERIC_FIXTURE_DO_NOT_LOG"
    candidate = {"source": "OpenAI"}
    evidence = {"E1": "Official model 4.7 is described with 12.5% measured change.",
                "E2": "The documentation explains the supported usage conditions.",
                "E3": "A separate selected limitation is 888888 requests.",
                "E4": "An unselected detail states 999999 requests."}
    selection = {"evidenceIds": ["E1", "E2", "E3"]}
    raw = deepcopy(DRAFT)
    raw["technicalExplanation"], raw["technicalScope"] = raw.pop("technical")
    # The mock tests literal token support, not semantic correctness.
    supported = dict(raw, summary=raw["summary"] + "4.7と12.5%は原文の表記です。")
    accepted = {"accept": True, "issues": []}
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "text_ai", side_effect=[
        selection, supported, accepted
    ]) as model:
        assert pub.editorial_draft("a", secret, candidate, evidence)["summary"] == supported["summary"]
        assert model.call_count == 3
        prompt = model.call_args_list[1].args[3]
        context = json.JSONDecoder().raw_decode(prompt)[0]
        assert context["sourceFacts"] == {k: evidence[k] for k in selection["evidenceIds"]}
        assert context["allowedNumericTokensByEvidenceId"] == {
            "E1": ["12.5%", "4.7"], "E2": [], "E3": ["888888"]}
        assert evidence["E4"] not in prompt and "999999" not in prompt
        assert "allowedNumericTokensByEvidenceId" in model.call_args_list[1].args[2]
    assert "12.5%" not in output.getvalue() and secret not in output.getvalue()
    # A selected-but-uncited token and a completely unselected token both fail.
    for value in ("888888", "999999", "777777", "12.50%"):
        output = StringIO()
        with redirect_stdout(output), patch.object(pub, "text_ai", side_effect=[
            selection, dict(raw, summary=raw["summary"] + value + secret)
        ]) as model:
            try:
                pub.editorial_draft("a", secret, candidate, evidence)
            except ValueError as err:
                assert str(err) == "Unsupported number or performance claim in draft"
            else:
                raise AssertionError("Uncited or invented number accepted")
            assert model.call_count == 2
        assert "NUMERIC_DIAGNOSTIC: unsupported_distinct_count=1" in output.getvalue()
        assert value not in output.getvalue() and secret not in output.getvalue()
    no_numbers = {"E1": "First official sentence.", "E2": "Second official sentence."}
    with patch.object(pub, "text_ai", side_effect=[
        {"evidenceIds": ["E1", "E2"]}, raw, accepted
    ]) as model:
        assert pub.editorial_draft("a", secret, candidate, no_numbers) == DRAFT
        assert model.call_count == 3
        context = json.JSONDecoder().raw_decode(model.call_args_list[1].args[3])[0]
        assert context["allowedNumericTokensByEvidenceId"] == {"E1": [], "E2": []}
    with patch.object(pub, "text_ai", side_effect=[
        {"evidenceIds": ["E1", "E2"]}, dict(raw, summary=raw["summary"] + "777777")
    ]) as model:
        try:
            pub.editorial_draft("a", secret, candidate, no_numbers)
        except ValueError as err:
            assert str(err) == "Unsupported number or performance claim in draft"
        else:
            raise AssertionError("Number accepted with empty allowlist")
        assert model.call_count == 2
    assert pub.numeric_tokens("4.7 12.5% 4.7 12.50%") == {"4.7", "12.5%", "12.50%"}
    print("NUMERIC_ALLOWLIST_TEST_OK: per-ID tokens, empty lists, cited-only validation, unchanged call ceiling")


def test_evidence_extraction_diagnostics():
    secret = "PRIVATE_SOURCE_FIXTURE_DO_NOT_LOG"
    candidate = {"title": "Official model update title", "summary": "The official summary has no terminal punctuation " + secret,
                 "url": "https://openai.com/" + secret, "hosts": ("openai.com",)}
    # Reproduce the existing title/summary/page boundary concatenation and 340-char clipping.
    long_sentence = "x" * 350 + " 987654."
    page = ("<main><p>Official model update title. " + long_sentence
            + "</p><p>Another complete official source sentence.</p></main>").encode()
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "fetch", return_value=page):
        result = pub.evidence_lines(candidate)
    assert result["E1"] == candidate["title"] + " " + candidate["summary"] + " Official model update title."
    assert result["E2"] == "x" * 340
    assert "987654" not in " ".join(result.values())
    assert result["E3"] == "Another complete official source sentence."
    logged = output.getvalue()
    assert "page_status=adopted page_reason=adoption_condition_met" in logged
    assert "clipped_count=1 retained_count=3" in logged
    assert secret not in logged and "987654" not in logged and "https://" not in logged
    # A short, unrelated page is excluded without changing the RSS fallback.
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "fetch", return_value=b"<p>Unrelated.</p>"):
        result = pub.evidence_lines(candidate)
    assert result == {"E1": candidate["title"] + " " + candidate["summary"]}
    assert "page_status=excluded page_reason=adoption_condition_not_met" in output.getvalue()
    for error, reason in ((ValueError(secret), "ValueError"),
                          (ValueError("Source exceeds bounded fetch size"), "Source_exceeds_bounded_fetch_size"),
                          (TimeoutError(secret), "TimeoutError")):
        output = StringIO()
        with redirect_stdout(output), patch.object(pub, "fetch", side_effect=error):
            result = pub.evidence_lines(candidate)
        assert result == {"E1": candidate["title"] + " " + candidate["summary"]}
        logged = output.getvalue()
        assert "page_status=fetch_failed page_reason=" + reason in logged
        assert "retained_count=1" in logged and secret not in logged
        with patch.object(pub, "text_ai") as model:
            try:
                pub.editorial_draft("a", secret, {"source": "OpenAI"}, result)
            except ValueError as err:
                assert str(err) == "Insufficient first-party evidence"
            else:
                raise AssertionError("Insufficient evidence accepted")
            assert model.call_count == 0
    # Enough distinct RSS sentences still work when the page cannot be fetched.
    rich = dict(candidate, summary="The official summary describes the model. A second sentence describes the documented limits.")
    with redirect_stdout(StringIO()), patch.object(pub, "fetch", side_effect=ValueError(secret)):
        assert len(pub.evidence_lines(rich)) == 2
    # Cap and duplicate/short counters reflect inspected segments only.
    rich = dict(candidate, title="Official model update title.", summary="A complete official source sentence. A complete official source sentence. Short.")
    page = ("<main>" + " ".join("Distinct official source sentence number " + str(i) + "." for i in range(30)) + "</main>").encode()
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "fetch", return_value=page):
        result = pub.evidence_lines(rich)
    assert len(result) == 26
    assert "duplicate_count=1" in output.getvalue() and "short_count=1" in output.getvalue()
    assert "split_count=34 inspected_count=28" in output.getvalue()
    assert "uninspected_count=6" in output.getvalue()
    # The page-size cap is distinct from individual sentence clipping.
    output = StringIO()
    with redirect_stdout(output), patch.object(pub, "fetch", return_value=b"<p>" + b"x" * 13000 + b"</p>"):
        result = pub.evidence_lines(candidate)
    assert len(result) == 1 and len(result["E1"]) == 340
    assert "page_clipped=1" in output.getvalue() and "clipped_count=1" in output.getvalue()
    print("EVIDENCE_DIAGNOSTIC_TEST_OK: fallback, boundary, caps, safe reason/counts, no AI on insufficient evidence")


def main():
    test_numeric_prompt_and_cited_only_validation()
    test_evidence_extraction_diagnostics()
    test_review_rejection_diagnostics()
    test_selection_and_numeric_diagnostics()
    test_safe_editorial_diagnostics()
    test_fact_first()
    test_model_json_recovery()
    original = Path(__file__).resolve().parents[1] / "src" / "data"
    with TemporaryDirectory() as td:
        temp = Path(td)
        data = temp / "src" / "data"
        archives = data / "issues"
        images = temp / "public" / "images" / "auto"
        archives.mkdir(parents=True)
        images.mkdir(parents=True)
        shutil.copy(original / "articles.json", data / "articles.json")
        shutil.copy(original / "issues" / "2026-11-10.json", archives / "2026-11-10.json")
        shutil.copy(original / "visuals.generated.json", data / "visuals.generated.json")
        source = pub.SOURCES[0]
        with patch.object(pub, "DATA", data), patch.object(pub, "ISSUES", archives), \
             patch.object(pub, "IMAGES", images), patch.object(pub, "SOURCES", (source,)), \
             patch.object(pub, "fetch", fake_fetch), \
             patch.object(pub, "editorial_draft", return_value=DRAFT), \
             patch.object(pub, "render_image", side_effect=fake_image):
            with patch.dict("os.environ", {"CF_ACCOUNT_ID": "0" * 32,
                                           "CF_WORKERS_AI_TOKEN": "fake-for-offline-test-only",
                                           "CF_WORKERS_FREE_CONFIRMED": "false"}):
                assert pub.generate_today(NOW) is False, "Free-plan flag must prevent publication"
                assert not (archives / "2026-11-13.json").exists()
            with patch.dict("os.environ", {"CF_ACCOUNT_ID": "0" * 32,
                                           "CF_WORKERS_AI_TOKEN": "fake-for-offline-test-only",
                                           "CF_WORKERS_FREE_CONFIRMED": "true"}):
                # Failed editorial processing must not change existing archives or request images.
                before = (data / "articles.json").read_bytes()
                # RSS has one retained segment when the title and summary join.
                # A failed page fetch must not reach the editor, API or image stage.
                def feed_only(url, hosts, *args, **kwargs):
                    if url.endswith("rss.xml"):
                        return FEED
                    raise ValueError("PRIVATE_SOURCE_FIXTURE_DO_NOT_LOG")
                with patch.object(pub, "fetch", side_effect=feed_only), \
                     patch.object(pub, "editorial_draft") as editor, \
                     patch.object(pub, "text_ai") as model, \
                     patch.object(pub, "api_request") as api, \
                     patch.object(pub, "render_image") as image:
                    output = StringIO()
                    with redirect_stdout(output):
                        assert pub.generate_today(NOW) is False
                    assert editor.call_count == model.call_count == api.call_count == image.call_count == 0
                    assert "retained_count=1" in output.getvalue()
                    assert "stage=source_evidence reason=Insufficient_first-party_evidence" in output.getvalue()
                    assert "PRIVATE_SOURCE_FIXTURE_DO_NOT_LOG" not in output.getvalue()
                assert (data / "articles.json").read_bytes() == before
                assert not (archives / "2026-11-13.json").exists()
                with patch.object(pub, "editorial_draft", side_effect=ValueError("Invalid fact selection")), \
                     patch.object(pub, "render_image") as image:
                    assert pub.generate_today(NOW) is False
                    assert image.call_count == 0
                assert (data / "articles.json").read_bytes() == before
                assert not (archives / "2026-11-13.json").exists()
                assert pub.generate_today(NOW) is True
                result = json.loads((data / "articles.json").read_text("utf-8"))
                assert result["issueDate"] == "2026-11-13"
                assert result["issueNumber"] == 2
                assert len(result["articles"]) == 1
                assert (archives / "2026-11-13.json").exists()
                assert (images / (result["articles"][0]["slug"] + ".jpg")).exists()
                assert pub.generate_today(NOW) is False, "Same-day repeat must not overwrite issue"
                assert (archives / "2026-11-10.json").exists(), "Original issue must be preserved"
                assert result["articles"][0]["sources"][0]["url"].startswith("https://openai.com/")
        print("INTEGRATION_TEST_OK: Free gate, generate, archive, visual, repeat protection")

if __name__ == "__main__":
    main()
