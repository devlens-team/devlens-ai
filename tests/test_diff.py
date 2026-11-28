from app.diff import DiffLine, diff_lines, new_file_lines


def numbers(lines):
    return [(line.number, line.added) for line in lines]


def test_multiple_hunks_use_new_file_numbers():
    patch = "@@ -1,3 +1,4 @@\n a\n+b\n c\n d\n@@ -10,2 +11,2 @@ def f():\n-old\n+new\n keep"
    assert numbers(new_file_lines(patch)) == [
        (1, False),
        (2, True),
        (3, False),
        (4, False),
        (11, True),
        (12, False),
    ]


def test_removed_lines_are_kept_without_numbers():
    assert diff_lines("@@ -5,2 +5 @@\n a\n-b") == [
        DiffLine(number=5, text="a", added=False),
        DiffLine(number=None, text="b", added=False),
    ]


def test_header_without_counts():
    assert new_file_lines("@@ -1 +1 @@\n-a\n+b\n") == [DiffLine(number=1, text="b", added=True)]


def test_no_newline_marker_is_ignored():
    patch = "@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n\\ No newline at end of file"
    assert numbers(new_file_lines(patch)) == [(1, True)]


def test_added_line_starting_with_plus_signs():
    assert new_file_lines("@@ -0,0 +1 @@\n+++i")[0].text == "++i"


def test_crlf_and_form_feed_do_not_shift_numbers():
    patch = "@@ -0,0 +1,2 @@\n+a\x0cb\r\n+c\r\n"
    assert new_file_lines(patch) == [
        DiffLine(number=1, text="a\x0cb", added=True),
        DiffLine(number=2, text="c", added=True),
    ]


def test_deleted_file_and_empty_patch_have_no_lines():
    assert new_file_lines("@@ -1,2 +0,0 @@\n-a\n-b") == []
    assert new_file_lines("") == []
