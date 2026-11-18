# -*- coding: utf-8 -*-
"""[2026-11-12] WGFileManager's lists, questions and messages in the theme:
the rounded card the Nova player uses (title and selection in the theme colour,
red title for errors) instead of the receiver skin's plain boxes. Same calls as
Screens.ChoiceBox / Screens.MessageBox; the receiver's own boxes stay as the
fallback should the player folder fail to load."""
try:
    from ..player.nova.novaplay_choice import NovaChoiceBox as _NovaChoiceBox, NovaMessageBox as _NovaMessageBox

    class ChoiceBox(_NovaChoiceBox):
        """[2026-11-12] the file manager's menus bigger than the player's: wider,
        taller rows, bigger text, 13 rows before it scrolls"""
        W, ROW, MAX_ROWS, FONT = 1500, 64, 13, 32

    class MessageBox(_NovaMessageBox):
        """[2026-11-12] messages and Yes/No questions in the same bigger size"""
        W, CPL, FONTS, TITLE, BTN = 1500, 80, ((32, 46), (28, 39), (24, 33)), 34, (280, 68, 32)
except Exception:                                   # pragma: no cover
    from Screens.ChoiceBox import ChoiceBox         # noqa: F401
    from Screens.MessageBox import MessageBox       # noqa: F401
