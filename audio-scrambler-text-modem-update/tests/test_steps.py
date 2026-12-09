"""Drives the stand-alone Steps window."""
import pytest

import steps
from test_desktop import click, wait, win  # noqa: F401  (win sets up fake sound)


@pytest.fixture
def steps_win(win):
    w = steps.steps_window()
    w.show()
    yield w
    w.close()


def test_steps(steps_win):
    win = steps_win
    win.use_demo()
    s = win.screens["Steps"]
    s.field.setText("pw")
    click(s.go)
    wait(s.result.isVisible)
    for i in range(6):
        click(s.group.button(i))
        assert s.stage.value() == i and s.title.text().endswith(s.NAMES[i])
        assert s.stages[i]["name"] == s.NAMES[i]
    s.frame.setValue(20)
    assert s.frame_text.text() == "Frame 20"
    win.use_demo()
    assert s.result.isHidden()
