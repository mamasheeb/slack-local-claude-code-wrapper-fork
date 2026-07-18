from slackagent.slack.format import chunk_message, md_to_mrkdwn


def test_bold_conversion():
    assert md_to_mrkdwn("this is **bold** text") == "this is *bold* text"
    assert md_to_mrkdwn("__also bold__") == "*also bold*"


def test_strikethrough():
    assert md_to_mrkdwn("~~gone~~") == "~gone~"


def test_links():
    assert md_to_mrkdwn("see [docs](https://x.com/a)") == "see <https://x.com/a|docs>"


def test_headings_become_bold_lines():
    assert md_to_mrkdwn("## Plan\nbody") == "*Plan*\nbody"
    assert md_to_mrkdwn("# **Loud**\n") == "*Loud*\n"


def test_bullets():
    assert md_to_mrkdwn("- one\n* two\n  - nested") == "• one\n• two\n  • nested"


def test_trailing_newline_before_fence_preserved():
    out = md_to_mrkdwn("intro line\n```\ncode\n```")
    assert out == "intro line\n```\ncode\n```"


def test_code_fences_untouched():
    src = "before **b**\n```python\n**not bold** [x](https://y)\n# not heading\n```\nafter **b**"
    out = md_to_mrkdwn(src)
    assert "```python\n**not bold** [x](https://y)\n# not heading\n```" in out
    assert out.startswith("before *b*")
    assert out.endswith("after *b*")


def test_chunk_short_text_single():
    assert chunk_message("hello") == ["hello"]
    assert chunk_message("   ") == []


def test_chunk_prefers_paragraph_breaks():
    text = ("para1 " * 100).strip() + "\n\n" + ("para2 " * 100).strip()
    chunks = chunk_message(text, limit=700)
    assert len(chunks) == 2
    assert chunks[0].endswith("para1")
    assert chunks[1].startswith("para2")


def test_chunk_hard_split_when_no_breaks():
    text = "x" * 9000
    chunks = chunk_message(text, limit=4000)
    assert all(len(c) <= 4010 for c in chunks)
    assert "".join(chunks) == text


def test_chunk_reopens_code_fence():
    body = "\n".join(f"line {i}" for i in range(200))
    text = f"```\n{body}\n```"
    chunks = chunk_message(text, limit=500)
    assert len(chunks) > 1
    for c in chunks:
        assert c.count("```") % 2 == 0, "every chunk must have balanced fences"
