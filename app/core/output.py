"""Putting text where the user wants it: the active window, the clipboard, or a file."""
from __future__ import annotations

import time


def copy(text: str) -> None:
    try:
        import pyperclip
        pyperclip.copy(text)
    except Exception:
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(text)


def paste_into_active_window(text: str, press_enter: bool = False) -> None:
    """Copy, then send Ctrl+V to whatever window had focus before we did."""
    copy(text)
    from pynput.keyboard import Controller, Key
    kb = Controller()
    time.sleep(0.15)
    with kb.pressed(Key.ctrl):
        kb.press("v")
        kb.release("v")
    if press_enter:
        time.sleep(0.05)
        kb.press(Key.enter)
        kb.release(Key.enter)
