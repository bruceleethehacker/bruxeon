from bruxeon import __author__, __version__
from bruxeon.banner import gradient, lerp_hex, render_banner, show_banner
from bruxeon.paths import config_dir, tour_marker, tour_seen


def test_banner_carries_name_author_and_version():
    text = render_banner().plain
    assert "BRUXEON" in text or "██" in text  # logo block
    assert f"BRUXEON v{__version__}" in text
    assert __author__ == "Veda Nishanth"
    assert "Veda Nishanth" in text


def test_banner_hidden_when_not_a_terminal(capsys, monkeypatch):
    monkeypatch.delenv("BRUXEON_NO_BANNER", raising=False)
    show_banner()  # pytest's stderr is not a TTY
    assert capsys.readouterr().err == ""


def test_banner_forced_prints_to_stderr(capsys):
    show_banner(force=True)
    out = capsys.readouterr()
    assert out.out == ""
    assert "Veda Nishanth" in out.err


def test_gradient_endpoints_and_wrap():
    assert lerp_hex("#000000", "#FFFFFF", 0.0) == "#000000"
    assert lerp_hex("#000000", "#FFFFFF", 1.0) == "#FFFFFF"
    assert gradient(1.0) == gradient(0.0)
    assert gradient(0.25).startswith("#") and len(gradient(0.25)) == 7


def test_config_dir_honours_override(tmp_path, monkeypatch):
    monkeypatch.setenv("BRUXEON_CONFIG_DIR", str(tmp_path))
    assert config_dir() == tmp_path
    assert tour_marker() == tmp_path / "tour-seen"
    assert not tour_seen()
    tour_marker().write_text("x")
    assert tour_seen()
