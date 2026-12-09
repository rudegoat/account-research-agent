"""Output hygiene: the brief goes in front of a hiring manager."""
from app.agent import plain_punctuation
from app.format import render_markdown


def test_em_and_en_dashes_become_plain_hyphens():
    assert "—" not in plain_punctuation("Stripe — a payments company")
    assert "–" not in plain_punctuation("hired in the last 6–12 months")
    assert plain_punctuation("6–12 months") == "6-12 months"
    assert plain_punctuation("Stripe — payments") == "Stripe - payments"


def test_smart_quotes_and_ellipsis_normalised():
    assert plain_punctuation("they're “evaluating” us…") == "they're \"evaluating\" us..."
    assert plain_punctuation("it’s") == "it's"


def test_plain_text_is_untouched():
    plain = "Ramp and coaching: what's your time-to-productivity for new SDRs?"
    assert plain_punctuation(plain) == plain


def test_no_double_spaces_left_behind():
    assert "  " not in plain_punctuation("a — b")


def test_a_score_followed_by_a_period_stays_in_the_sentence():
    html = render_markdown("It stores an ICP score of 85. These figures are fixture values.")
    assert "<li>" not in html
    assert "85" in html
    assert "These figures are fixture values." in html


def test_inlined_short_list_still_splits():
    html = render_markdown("Questions 1. Who owns it? 2. Which tools?")
    assert html.count("<li>") == 2
    assert "Who owns it?" in html
    assert "Which tools?" in html
