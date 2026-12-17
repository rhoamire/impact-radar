from app.services.text_diff import diff, split_lines


def test_identical_text_has_no_changes():
    r = diff("a\nb", "a\nb")
    assert (r.lines_added, r.lines_removed) == (0, 0)
    assert r.text == "  a\n  b"


def test_single_changed_line_is_one_removal_and_one_addition():
    r = diff("a\nb\nc", "a\nX\nc")
    assert (r.lines_added, r.lines_removed) == (1, 1)
    assert r.text == "  a\n- b\n+ X\n  c"


def test_pure_append_and_pure_removal_and_empty_old():
    assert (diff("a", "a\nb").lines_added, diff("a", "a\nb").lines_removed) == (1, 0)
    assert (diff("a\nb", "a").lines_added, diff("a\nb", "a").lines_removed) == (0, 1)
    r = diff("", "x\ny")
    assert (r.lines_added, r.lines_removed) == (2, 0) and r.text == "+ x\n+ y"


def test_tie_break_matches_the_java_lcs_walk():
    # a!=b and both directions have LCS 1, so Java deletes first: "- a", "  b", "+ a"
    r = diff("a\nb", "b\na")
    assert r.text == "- a\n  b\n+ a"
    assert (r.lines_added, r.lines_removed) == (1, 1)


def test_splits_on_every_java_line_break():
    # Java's \R = \r\n | \n \x0B \f \r \u0085 \u2028 \u2029 ; a plain split("\n") would not
    assert split_lines("a\r\nb\u2028c\u0085d\re\x0bf\x0cg\u2029h") == list("abcdefgh")


def test_trailing_newline_is_kept_as_an_empty_last_line():
    # Java: "a\n".split("\\R", -1) -> ["a", ""]
    assert split_lines("a\n") == ["a", ""]
    r = diff("a\n", "a")
    assert (r.lines_added, r.lines_removed) == (0, 1)
