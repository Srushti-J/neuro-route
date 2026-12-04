"""Vision/audio support: modality detection, capability-constrained routing, attachment delivery."""
import pytest
from conftest import OOP, run, GOOD_VERDICT

from app.config import Settings
from app.core import analyzer
from app.core.budget import Budget
from app.core.complexity import estimate_complexity
from app.core.risk import assess_risk
from app.core.router import route
from app.providers.base import Attachment
from app.providers.registry import default_registry

IMG = Attachment("image/png", b"\x89PNG fake", "pic.png")
AUD = Attachment("audio/wav", b"RIFF fake", "clip.wav")
DESC = "The image shows a cat sitting on a wooden table next to a window, with sunlight falling across the surface and the fur."


def plan_for(q, mods, reg=None):
    a = analyzer.analyze(q, modalities=set(mods))
    cx = estimate_complexity(a)
    return route(a, cx, assess_risk(q), "BALANCED", reg or default_registry(Settings()), Budget()), a, cx


def test_modality_detected_and_scored():
    a = analyzer.analyze("What is in this image?", modalities={"image"})
    assert a.has_image and a.category == "vision" and a.modality == "text+image"
    assert estimate_complexity(a).factors["multimodal"] == 10.0


def test_image_routes_only_to_vision_capable_models():
    p, _, _ = plan_for("What is in this image?", {"image"})
    assert p.primary in ("gemma", "gemini") and "qwen" in p.rejected and "vision" in p.rejected["qwen"]


def test_audio_routes_only_to_gemini():
    p, _, _ = plan_for("Transcribe this recording.", {"audio"})
    assert p.primary == "gemini" and "audio" in p.rejected["gemma"]


def test_audio_with_gemini_down_is_explicit_error_not_silent_substitution():
    reg = default_registry(Settings())
    reg.mark_unavailable("gemini", "no key")
    with pytest.raises(RuntimeError, match="audio"):
        plan_for("Transcribe this recording.", {"audio"}, reg)


def test_image_with_gemma_down_falls_to_gemini():
    reg = default_registry(Settings())
    reg.mark_unavailable("gemma", "down")
    p, _, _ = plan_for("What is in this image?", {"image"}, reg)
    assert p.primary == "gemini"


def test_attachments_reach_provider_and_graph_has_modality_node(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": DESC})
    res = run(eng.run("What is in this image?", attachments=[IMG]))
    assert ol.attachment_calls[0] == ("gemma3:4b", ["image"])
    assert any(n["id"] == "modality" for n in res["graph"]["nodes"]) and res["analysis"]["has_image"]
    assert res["success"]


def test_audio_request_uses_gemini_and_passes_audio(engine_factory):
    eng, ol, ge = engine_factory(script_gemini={"gemini-2.5-flash": "The recording says hello and thanks for calling the support line today."})
    res = run(eng.run("Transcribe this recording.", attachments=[AUD]))
    assert ge.attachment_calls[0] == ("gemini-2.5-flash", ["audio"]) and not ol.calls


def test_text_only_never_sends_attachments(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP})
    run(eng.run("What is object-oriented programming?"))
    assert ol.attachment_calls[0][1] == []


def test_escalation_for_image_stays_on_capable_models(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": "I'm not sure.", "qwen2.5-coder:7b": "SHOULD NOT RUN"},
                                 script_gemini={"gemini-2.5-flash": DESC})
    res = run(eng.run("What is in this image?", mode="ECONOMY", attachments=[IMG]))
    assert not any(m == "qwen2.5-coder:7b" for m, _ in ol.calls)
    assert res["models_used"][-1].startswith("gemini")


def test_fixed_pipeline_respects_capabilities(engine_factory):
    eng, ol, ge = engine_factory(script_gemini={"gemini-2.5-flash": DESC})
    res = run(eng.run("What is in this image?", fixed=True, attachments=[IMG]))
    assert res["models_used"] == ["gemini/gemini-2.5-flash"]
