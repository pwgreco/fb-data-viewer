from fbviewer.fixture import moj
from fbviewer.text import fix_obj, fix_text, kind_of, to_seconds


def test_fix_text_undoes_facebook_mojibake():
    assert fix_text(moj("Café ☕ 😀")) == "Café ☕ 😀"


def test_fix_text_leaves_correct_text_alone():
    assert fix_text("plain ascii") == "plain ascii"
    assert fix_text("Zürich") == "Zürich"  # not valid mojibake: unchanged


def test_fix_obj_recurses():
    assert fix_obj({"a": [moj("é")], moj("ü"): 1}) == {"a": ["é"], "ü": 1}


def test_to_seconds_handles_ms_s_and_junk():
    assert to_seconds(1560600000) == 1560600000.0
    assert to_seconds(1560600000123) == 1560600000.123
    assert to_seconds(0) is None
    assert to_seconds(None) is None
    assert to_seconds(True) is None


def test_kind_of():
    assert kind_of("a/b.JPG") == "image"
    assert kind_of("x.mp4") == "video"
    assert kind_of("x.m4a") == "audio"
    assert kind_of("message_1.json") == "json"
    assert kind_of("x.html") == "other"
