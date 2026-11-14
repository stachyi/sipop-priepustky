"""Tučný rez písma pre PDF: Windows (arialbd.ttf) aj Linux (DejaVuSans-Bold.ttf)."""

from core.exports import bold_font_path


def test_windows_naming(tmp_path):
    (tmp_path / "arial.ttf").touch()
    (tmp_path / "arialbd.ttf").touch()
    assert bold_font_path(tmp_path / "arial.ttf") == tmp_path / "arialbd.ttf"


def test_linux_naming(tmp_path):
    (tmp_path / "DejaVuSans.ttf").touch()
    (tmp_path / "DejaVuSans-Bold.ttf").touch()
    assert bold_font_path(tmp_path / "DejaVuSans.ttf") == tmp_path / "DejaVuSans-Bold.ttf"


def test_falls_back_to_regular(tmp_path):
    (tmp_path / "font.ttf").touch()
    assert bold_font_path(tmp_path / "font.ttf") == tmp_path / "font.ttf"
