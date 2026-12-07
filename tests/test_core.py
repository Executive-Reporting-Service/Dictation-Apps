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
