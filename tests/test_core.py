import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import hardware
from app.core.config import Profile
from app.core.engine import FakeEngine, make_engine, to_mono_16k
from app.core.modes import Mode, run_mode
from app.core.postprocess import Options, parse_glossary, process


def test_fillers_and_punctuation():
    r = process("um so I need to check reporter base comma then email the client period",
                Options(glossary={"reporter base": "ReporterBase"}))
    assert r.text == "So I need to check ReporterBase, then email the client."


def test_scratch_that_and_send():
    r = process("the job is at 9 am period scratch that the job is at 10 am period send it")
    assert r.text == "The job is at 10 am."
    assert r.command == "send"


def test_like_filler_keeps_real_like():
    assert process("i think, like, we should go question mark").text == "I think we should go?"
    assert process("I would like to go").text == "I would like to go"


def test_bullets_and_paragraphs():
    assert process("bullet point first item bullet point second item").text == "- First item\n- Second item"
    assert "\n\n" in process("hello new paragraph goodbye").text


def test_glossary_parse():
    g = parse_glossary("# comment\nE R S => ERS\nrb nine = RB9\n")
    assert g == {"E R S": "ERS", "rb nine": "RB9"}


def _hw(**kw):
    h = hardware.Hardware(cpu_threads=8, ram_gb=16)
    for k, v in kw.items():
        setattr(h, k, v)
    return h


def test_recommendations_cpu_only():
    assert hardware.recommend_bark(_hw(ram_gb=8))[:2] == ("base", "cpu")
    assert hardware.recommend_bark(_hw(ram_gb=16), prefer_clean=True)[:2] == ("clean", "cpu")
    assert hardware.recommend_llm(_hw(ram_gb=4)) is None


def test_recommendations_gpu():
    rtx = _hw(cuda_usable=True, nvidia_compute_cap=8.6, nvidia_vram_gb=8)
    assert hardware.recommend_bark(rtx)[:2] == ("pro", "cuda")
    old = _hw(cuda_usable=True, nvidia_compute_cap=7.5, nvidia_vram_gb=4)
    assert hardware.recommend_bark(old)[:2] == ("plus", "cuda")


def test_missing_model_falls_back_to_demo(tmp_path):
    e = make_engine(tmp_path, "plus")
    assert isinstance(e, FakeEngine)
    assert "demo" in e.transcribe(np.zeros(16000, dtype=np.float32))


def test_resample():
    assert len(to_mono_16k(np.zeros((48000, 2)), 48000)) == 16000


def test_profiles_load_and_fallbacks_format():
    for pid in ("ers", "whiskers"):
        p = Profile.load(pid)
        assert p.modes[0].id == "dictate"
        for m in p.modes:
            out, used = run_mode(m, "A cat named Biscuit. Gets lost.", llm=None, context="ctx")
            assert out and not used


def test_ers_has_email_and_prompt_modes():
    ids = [m.id for m in Profile.load("ers").modes]
    for want in ("email", "reply", "prompt", "meeting", "todo", "intake"):
        assert want in ids


def test_humanize_strips_ai_tells():
    from app.core.humanize import clean
    out = clean("I hope this email finds you well. We will leverage our robust team — it starts at 10. "
                "Please feel free to reach out with any questions.")
    assert "finds you well" not in out and "leverage" not in out and "—" not in out
    assert "reach out" not in out
    assert out.startswith("We will use our solid team")


def test_writing_models_fit_the_pc():
    assert hardware.recommend_llms(_hw(ram_gb=32)) == {"office": "phi4-mini", "creative": "gemma3:4b"}
    assert hardware.recommend_llms(_hw(ram_gb=8)) == {"office": "gemma3:1b", "creative": "gemma3:1b"}
    assert hardware.recommend_llms(_hw(ram_gb=4)) is None


def test_creative_modes_marked():
    kinds = {m.id: m.kind for m in Profile.load("whiskers").modes}
    assert kinds["story"] == "creative" and kinds["email"] == "office"
    ers = {m.id: m for m in Profile.load("ers").modes}
    assert ers["prompt"].humanize is False   # prompts go to another AI; leave them structured
