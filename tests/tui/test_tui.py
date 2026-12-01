"""Tests for the TUI module."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast
from unittest.mock import MagicMock

import pytest

from piou import Cli, Option, Secret
from piou.utils import CommandOption
from piou.command import Command, CommandGroup
from piou.tui import (
    TuiContext,
    TuiOption,
    get_tui_context,
    TuiApp,
    TuiState,
    SeverityLevel,
    set_tui_context,
    History,
    CssClass,
)
from piou.tui.runner import CommandRunner
from piou.tui.suggester import (
    CommandSuggester,
    OptionContext,
    SuggestionState,
    get_command_for_path,
    get_command_suggestions,
    get_subcommand_suggestions,
    get_value_suggestions,
    parse_option_context,
)
from piou.tui.utils import get_command_help
from piou.tui.value_picker import ValuePicker

# Check if textual is available
pytest.importorskip("textual")

if TYPE_CHECKING:
    from textual.widget import Widget


@pytest.fixture
def temp_history_file():
    """Create a temporary path for history testing (file doesn't exist initially)."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".history", delete=False) as f:
        path = Path(f.name)
    # Delete the file so tests start with non-existent file
    path.unlink(missing_ok=True)
    yield path
    path.unlink(missing_ok=True)


@pytest.fixture
def sample_cli():
    """Create a sample CLI for testing."""
    cli = Cli(description="Test CLI")

    @cli.command(cmd="hello", help="Say hello")
    def hello(name: str = Option(..., help="Name to greet")):
        print(f"Hello, {name}!")

    @cli.command(cmd="add", help="Add numbers")
    def add(
        a: int = Option(..., help="First number"),
        b: int = Option(..., help="Second number"),
    ):
        print(f"{a + b}")

    @cli.command(cmd="greet", help="Greet someone")
    def greet(
        name: str = Option(..., help="Name"),
        loud: bool = Option(False, "-l", "--loud", help="Shout"),
    ):
        msg = f"Hi, {name}!"
        print(msg.upper() if loud else msg)

    return cli


@pytest.fixture
def tui_state(sample_cli, temp_history_file):
    """Create a TuiState for testing."""
    commands = list(sample_cli.commands.values())
    return TuiState(
        cli_name="test-cli",
        description=sample_cli.description,
        group=sample_cli.group,
        commands=commands,
        commands_map={f"/{cmd.name}": cmd for cmd in commands},
        history=History(file=temp_history_file),
        runner=CommandRunner(
            group=sample_cli.group,
            formatter=sample_cli.formatter,
            hide_internal_errors=True,
        ),
        on_ready=None,
    )


@pytest.fixture
def cli_with_subcommands():
    """Create a CLI with nested subcommands for testing."""
    cli = Cli(description="Test CLI")

    @cli.command(cmd="hello", help="Say hello")
    def hello(name: str = Option(..., help="Name to greet")):
        print(f"Hello, {name}!")

    @cli.command(cmd="noargs", help="Command with no args")
    def noargs():
        print("No args!")

    @cli.command(cmd="greet", help="Greet someone")
    def greet(
        name: str = Option(..., help="Name"),
        loud: bool = Option(False, "-l", "--loud", help="Shout"),
    ):
        msg = f"Hi, {name}!"
        print(msg.upper() if loud else msg)

    stats = cli.add_command_group("stats", help="Statistics commands")

    @stats.command(cmd="uploads", help="Show upload stats")
    def uploads():
        print("Uploads stats")

    @stats.command(cmd="downloads", help="Show download stats")
    def downloads(path: str = Option(..., help="Path to check")):
        print(f"Downloads for {path}")

    return cli


@pytest.fixture
def mock_app(cli_with_subcommands):
    """Create a mock TuiApp with the test CLI state."""
    app = MagicMock()
    app.state = MagicMock()
    app.state.group = cli_with_subcommands.group
    app.suggestions = SuggestionState()
    return app


class TestHistory:
    def test_empty_history(self, temp_history_file):
        """Test history with no existing file."""
        history = History(file=temp_history_file)
        assert history.entries == []
        assert history.index == -1

    def test_load_existing_history(self, temp_history_file):
        """Test loading history from existing file (newest first)."""
        temp_history_file.write_text("cmd1\ncmd2\ncmd3")
        history = History(file=temp_history_file)
        assert history.entries == ["cmd3", "cmd2", "cmd1"]

    def test_append_entry(self, temp_history_file):
        """Test appending entries to history."""
        history = History(file=temp_history_file)
        history.append("new_command")
        assert history.entries[0] == "new_command"
        # Verify it was written to file
        assert "new_command" in temp_history_file.read_text()

    @pytest.mark.parametrize(
        "direction,start_index,expected_sequence",
        [
            pytest.param("up", -1, [("cmd1", 0), ("cmd2", 1), ("cmd3", 2), ("cmd3", 2)], id="up"),
            pytest.param("down", 2, [("cmd2", 1), ("cmd1", 0), (None, -1)], id="down"),
        ],
    )
    def test_navigate(self, temp_history_file, direction, start_index, expected_sequence):
        """Test navigating through history in both directions."""
        history = History(file=temp_history_file)
        history.entries = ["cmd1", "cmd2", "cmd3"]
        history.index = start_index

        for expected_entry, expected_index in expected_sequence:
            assert history.navigate(direction) == expected_entry
            assert history.index == expected_index

    @pytest.mark.parametrize("direction", [pytest.param("up", id="up"), pytest.param("down", id="down")])
    def test_navigate_empty_history(self, temp_history_file, direction):
        """Test navigation with empty history returns None."""
        history = History(file=temp_history_file)
        assert history.navigate(direction) is None

    def test_reset_index(self, temp_history_file):
        """Test resetting navigation index."""
        history = History(file=temp_history_file)
        history.entries = ["cmd1", "cmd2"]
        history.navigate("up")
        history.navigate("up")
        assert history.index == 1

        history.reset_index()
        assert history.index == -1

    def test_save_truncates(self, temp_history_file):
        """Test that save truncates history to max entries."""
        history = History(file=temp_history_file)
        history.entries = [f"cmd{i}" for i in range(100)]
        history.save(max_entries=10)

        saved = temp_history_file.read_text().strip().split("\n")
        assert len(saved) == 10


class TestTuiApp:
    async def test_app_compose(self, tui_state):
        """Test that the app composes correctly."""
        app = TuiApp(state=tui_state)
        async with app.run_test():
            # Check basic structure
            assert app.query_one("#name")
            assert app.query_one("#description")
            assert app.query_one("#messages")
            assert app.query_one("#suggestions")
            assert app.query_one("#input-row")

    async def test_streaming_message_survives_bracketed_chunks(self, tui_state):
        """Streamed text with brackets must not break the widget."""
        from piou.tui.widgets import StreamingMessage

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            msg = StreamingMessage("")
            app.mount_widget(msg)
            await pilot.pause()
            # A stray/unbalanced bracket used to raise MarkupError and, because
            # the whole buffer is re-parsed on every append, freeze the widget.
            for chunk in ["See [link=", "the [bold]docs[/bold]", " for info"]:
                msg.append(chunk)
            assert msg._text == "See [link=the [bold]docs[/bold] for info"
            assert "[link=" in str(msg.render())

    async def test_on_tui_ready_called(self):
        """Test that tui_on_ready callback is called when app is ready."""
        cli = Cli(description="Test CLI")
        callback_called = False

        @cli.tui_on_ready
        def on_ready():
            nonlocal callback_called
            callback_called = True

        async with cli.tui_app().run_test():
            assert callback_called

    async def test_command_suggestions_appear(self, tui_state):
        """Test that typing / shows command suggestions."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            await pilot.press("/")
            await pilot.pause()

            suggestions = app.query(f".{CssClass.SUGGESTION}")
            # Should have /help plus the 3 commands
            assert len(suggestions) >= 4

    async def test_command_filter(self, tui_state):
        """Test that suggestions are filtered by input."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            await pilot.press("/", "h")
            await pilot.pause()

            suggestions = app.query(f".{CssClass.SUGGESTION}")
            # Should match /help and /hello
            assert len(suggestions) == 2

    async def test_suggestion_navigation(self, tui_state):
        """Test navigating through suggestions with arrow keys."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            await pilot.press("/")
            await pilot.pause()

            # First suggestion should be selected by default
            selected = app.query(f".{CssClass.SELECTED}")
            assert len(selected) == 1

            # Press down to select next
            await pilot.press("down")
            await pilot.pause()

            # Check that selection moved
            assert app.suggestions.index == 1

    async def test_tab_completes_command(self, tui_state):
        """Test that Tab completes the selected command."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            await pilot.press("/", "a", "d")  # Type /ad to match /add
            await pilot.pause()

            await pilot.press("tab")
            await pilot.pause()

            inp = app.query_one(Input)
            # Should complete to /add with first arg placeholder
            assert "/add" in inp.value

    async def test_execute_command(self, tui_state):
        """Test executing a command."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            # Type and submit a command
            inp = app.query_one(Input)
            inp.value = "/add 2 3"
            await pilot.press("enter")
            await pilot.pause()

            # Check that output was displayed
            outputs = app.query(f".{CssClass.OUTPUT}")
            assert len(outputs) >= 1
            # The output should contain "5" (2 + 3)
            output_text = str(outputs[-1].render())
            assert "5" in output_text

    async def test_help_command(self, tui_state):
        """Test the /help command."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            inp = app.query_one(Input)
            inp.value = "/help"
            await pilot.press("enter")
            await pilot.pause()

            outputs = app.query(f".{CssClass.OUTPUT}")
            assert len(outputs) >= 1

    @pytest.mark.parametrize(
        "initial_value,expect_cleared,expect_exit_hint",
        [
            pytest.param("/hello world", True, False, id="with-input"),
            pytest.param("", False, True, id="empty-input"),
        ],
    )
    async def test_ctrl_c(self, tui_state, initial_value, expect_cleared, expect_exit_hint):
        """Test Ctrl+C clears input when present, shows exit hint when empty."""
        from textual.widgets import Input, Static

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            inp = app.query_one(Input)
            inp.value = initial_value

            await pilot.press("ctrl+c")
            await pilot.pause()

            if expect_cleared:
                assert inp.value == ""
            if expect_exit_hint:
                hint = app.query_one("#hint", Static)
                assert hint.display is True
                assert app.exit_pending is True

    async def test_history_navigation(self, tui_state):
        """Test history navigation with up/down arrows."""
        # Pre-populate history
        tui_state.history.append("/hello world")
        tui_state.history.append("/add 1 2")

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            await pilot.press("up")
            await pilot.pause()

            inp = app.query_one(Input)
            # Most recent entry first
            assert inp.value == "/add 1 2"

            await pilot.press("up")
            await pilot.pause()
            # Then older entries
            assert inp.value == "/hello world"

    async def test_command_added_to_history(self, tui_state):
        """Test that executed commands are added to history."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            inp = app.query_one(Input)
            inp.value = "/add 5 5"
            await pilot.press("enter")
            await pilot.pause()

            assert app.history.entries[0] == "/add 5 5"

    @pytest.mark.parametrize(
        "input_value,expected_history",
        [
            pytest.param("//hello world", "/hello world", id="double-slash"),
            pytest.param("///hello world", "/hello world", id="triple-slash"),
            pytest.param("!ls", "!ls", id="shell-command"),
        ],
    )
    async def test_history_normalizes_slashes(self, tui_state, input_value, expected_history):
        """Test that history normalizes multiple leading slashes to single."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            inp = app.query_one(Input)
            inp.value = input_value
            await pilot.press("enter")
            await pilot.pause()

            assert app.history.entries[0] == expected_history

    async def test_message_displayed_on_submit(self, tui_state):
        """Test that submitted input is shown in messages."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            inp = app.query_one(Input)
            inp.value = "/hello test"
            await pilot.press("enter")
            await pilot.pause()

            messages = app.query(f".{CssClass.MESSAGE}")
            assert len(messages) >= 1

    async def test_error_output(self, tui_state):
        """Test that errors are displayed with error class."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            # Try to execute add without proper arguments
            inp = app.query_one(Input)
            inp.value = "/add notanumber 3"
            await pilot.press("enter")
            await pilot.pause()

            errors = app.query(f".{CssClass.ERROR}")
            assert len(errors) >= 1

    async def test_initial_input_auto_executes(self, tui_state):
        """Test that initial_input auto-executes the command on ready."""
        app = TuiApp(state=tui_state, initial_input="/add 2 3")
        async with app.run_test() as pilot:
            from textual.widgets import Input

            await pilot.pause()

            inp = app.query_one(Input)
            # Input should be cleared after auto-execute
            assert inp.value == ""
            # Command message should be displayed
            messages = app.query(f".{CssClass.MESSAGE}")
            assert any("> /add 2 3" in str(m.render()) for m in messages)
            # Output should be displayed
            outputs = app.query(f".{CssClass.OUTPUT}")
            assert any("5" in str(o.render()) for o in outputs)

    async def test_silent_queue_suppresses_message(self, tui_state):
        """Test that silent_queue=True suppresses the > command message."""
        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            from textual.widgets import Input

            app.silent_queue = True
            inp = app.query_one(Input)
            inp.value = "/add 1 1"
            await pilot.press("enter")
            await pilot.pause()

            # Message should NOT be displayed when silent
            messages = app.query(f".{CssClass.MESSAGE}")
            assert not any("> /add 1 1" in str(m.render()) for m in messages)
            # But output should still appear
            outputs = app.query(f".{CssClass.OUTPUT}")
            assert any("2" in str(o.render()) for o in outputs)

    @pytest.mark.parametrize(
        "method,rule_id",
        [
            pytest.param("set_rule_above", "rule-above", id="above"),
            pytest.param("set_rule_below", "rule-below", id="below"),
        ],
    )
    async def test_set_rule(self, tui_state, method, rule_id):
        """Test set_rule_* add_class, remove_class, and line_style."""
        from textual.widgets import Rule

        app = TuiApp(state=tui_state)
        async with app.run_test():
            rule = app.query_one(f"#{rule_id}", Rule)
            set_rule = getattr(app, method)

            # add_class preserves existing
            rule.add_class("original-class")
            set_rule(add_class="new-class")
            assert "original-class" in rule.classes
            assert "new-class" in rule.classes

            # remove_class removes
            set_rule(remove_class="new-class")
            assert "new-class" not in rule.classes

            # line_style changes
            set_rule(line_style="double")
            assert rule.line_style == "double"

    async def test_custom_css_injection(self, tui_state):
        """Test that custom CSS is added to the app's stylesheet."""
        custom_css = "Rule.custom-test { color: red; }"
        app = TuiApp(state=tui_state, css=custom_css)
        async with app.run_test():
            # Verify CSS was added to stylesheet by checking selector_names
            all_selector_names = {name for rule in app.stylesheet.rules for name in rule.selector_names}
            assert ".custom-test" in all_selector_names

    @pytest.mark.parametrize(
        "get_app",
        [
            pytest.param(lambda cli, css: cli.tui_app(css=css), id="tui_app"),
            pytest.param(lambda cli, css: cli.tui_cli().get_app(css=css), id="tui_cli.get_app"),
        ],
    )
    async def test_custom_css_via_cli(self, cli_with_subcommands, get_app):
        """Test that custom CSS can be passed through Cli methods."""
        custom_css = "Rule.custom-via-cli { color: blue; }"
        app = get_app(cli_with_subcommands, custom_css)
        async with app.run_test():
            # Verify CSS was added to stylesheet by checking selector_names
            all_selector_names = {name for rule in app.stylesheet.rules for name in rule.selector_names}
            assert ".custom-via-cli" in all_selector_names

    @pytest.mark.parametrize(
        "content,expected_display",
        [
            pytest.param("tokens: 100", True, id="string-shows"),
            pytest.param(None, False, id="none-hides"),
        ],
    )
    async def test_set_status_above(self, tui_state, content, expected_display):
        """Test set_status_above shows/hides the status area based on content."""
        from textual.widgets import Static

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            app.set_status_above(content)
            await pilot.pause()

            status = app.query_one("#status-above", Static)
            assert status.display is expected_display


@pytest.fixture
def reset_context():
    """Reset context before and after each test."""
    set_tui_context(TuiContext())
    yield
    set_tui_context(TuiContext())


class TestCommandRunner:
    """Tests for the CommandRunner class."""

    def test_clear_queue(self, tui_state):
        """Test clear_queue removes all pending commands and returns count."""
        runner = tui_state.runner
        runner.queue_command("/cmd1")
        runner.queue_command("/cmd2")
        runner.queue_command("/cmd3")

        count = runner.clear_queue()

        assert count == 3
        assert runner.command_queue.empty()

    def test_clear_queue_empty(self, tui_state):
        """Test clear_queue on empty queue returns 0."""
        runner = tui_state.runner
        count = runner.clear_queue()
        assert count == 0

    def test_pending_count(self, tui_state):
        """Test pending_count tracks queued commands."""
        runner = tui_state.runner
        assert runner.pending_count == 0

        runner.queue_command("/cmd1")
        assert runner.pending_count == 1

        runner.queue_command("/cmd2")
        assert runner.pending_count == 2

        runner.clear_queue()
        assert runner.pending_count == 0


class TestTuiSplit:
    """Tests for the tui_split function."""

    @pytest.mark.parametrize(
        "value, expected",
        [
            pytest.param("/help", ["/help"], id="simple-command"),
            pytest.param("/send hello world", ["/send", "hello", "world"], id="positional-args"),
            pytest.param(
                '/send "hello world" -m model',
                ["/send", "hello world", "-m", "model"],
                id="double-quoted-string",
            ),
            pytest.param(
                "/send Quel est l'arrondissement -m model",
                ["/send", "Quel", "est", "l'arrondissement", "-m", "model"],
                id="apostrophe-in-word",
            ),
            pytest.param(
                "/send it's a test -m model",
                ["/send", "it's", "a", "test", "-m", "model"],
                id="contraction",
            ),
            pytest.param(
                '/send "l\'hotel est beau" -m model',
                ["/send", "l'hotel est beau", "-m", "model"],
                id="apostrophe-inside-double-quotes",
            ),
            pytest.param(
                "/send 'Baguette des Franciliens'",
                ["/send", "'Baguette", "des", "Franciliens'"],
                id="single-quotes-are-literal",
            ),
        ],
    )
    def test_tui_split(self, value, expected):
        from piou.tui.runner import tui_split

        assert tui_split(value) == expected

    @pytest.mark.parametrize(
        "args, expected",
        [
            pytest.param(("hello",), "hello", id="simple"),
            pytest.param(("-m", "model"), "-m model", id="flag-and-value"),
            pytest.param(
                ("text with spaces", "-m", "model"),
                '"text with spaces" -m model',
                id="space-in-arg",
            ),
            pytest.param(
                ("l'arrondissement",),
                "l'arrondissement",
                id="apostrophe-no-space",
            ),
            pytest.param(
                ("it's a 'test'", "-m", "model"),
                "\"it's a 'test'\" -m model",
                id="apostrophe-with-space",
            ),
        ],
    )
    def test_tui_join(self, args, expected):
        from piou.tui.runner import tui_join

        assert tui_join(args) == expected

    @pytest.mark.parametrize(
        "args",
        [
            pytest.param(("hello", "world"), id="simple-args"),
            pytest.param(("-m", "model", "text with spaces"), id="flag-and-quoted"),
            pytest.param(
                ("Where can I find l'hotel?", "-m", "model"),
                id="apostrophe-with-space",
            ),
        ],
    )
    def test_tui_join_split_roundtrip(self, args):
        from piou.tui.runner import tui_join, tui_split

        joined = tui_join(args)
        assert tui_split(joined) == list(args)


class TestTuiContext:
    """Tests for the TuiContext class."""

    @pytest.mark.parametrize(
        "with_tui,expected_is_tui",
        [
            pytest.param(False, False, id="no-tui"),
            pytest.param(True, True, id="with-tui"),
        ],
    )
    def test_is_tui(self, with_tui: bool, expected_is_tui: bool):
        """Test is_tui property reflects whether TUI is attached."""
        ctx = TuiContext()
        if with_tui:
            ctx.tui = MagicMock(spec=TuiApp)
        assert ctx.is_tui is expected_is_tui

    @pytest.mark.parametrize(
        "queue_count,expected_pending",
        [
            pytest.param(0, 0, id="empty-queue"),
            pytest.param(3, 3, id="with-pending"),
        ],
    )
    async def test_pending_count(self, tui_state, queue_count, expected_pending):
        """Test pending_count returns the number of queued commands."""
        app = TuiApp(state=tui_state)
        async with app.run_test():
            ctx = get_tui_context()
            for i in range(queue_count):
                tui_state.runner.queue_command(f"/cmd{i}")
            assert ctx.pending_count == expected_pending

    def test_pending_count_no_tui(self):
        """Test pending_count returns 0 when not in TUI mode."""
        ctx = TuiContext()
        assert ctx.pending_count == 0

    def test_clear_queue_no_tui(self):
        """Test clear_queue returns 0 when not in TUI mode."""
        ctx = TuiContext()
        assert ctx.clear_queue() == 0

    async def test_set_silent_queue(self, tui_state):
        """Test set_silent_queue updates app.silent_queue flag."""
        app = TuiApp(state=tui_state)
        async with app.run_test():
            ctx = get_tui_context()
            assert app.silent_queue is False

            ctx.set_silent_queue(True)
            assert app.silent_queue is True

            ctx.set_silent_queue(False)
            assert app.silent_queue is False

    def test_set_silent_queue_no_tui(self):
        """Test set_silent_queue is a no-op when not in TUI mode."""
        ctx = TuiContext()
        ctx.set_silent_queue(True)  # Should not raise

    @pytest.mark.parametrize(
        "with_tui,severity",
        [
            pytest.param(False, "information", id="no-tui-information"),
            pytest.param(False, "warning", id="no-tui-warning"),
            pytest.param(False, "error", id="no-tui-error"),
            pytest.param(True, "information", id="with-tui-information"),
            pytest.param(True, "warning", id="with-tui-warning"),
            pytest.param(True, "error", id="with-tui-error"),
        ],
    )
    def test_notify(self, with_tui: bool, severity: SeverityLevel):
        """Test notify() is a no-op without TUI, calls TUI.notify with TUI."""
        ctx = TuiContext()
        tui = MagicMock(spec=TuiApp) if with_tui else None
        ctx.tui = tui
        ctx.notify("Hello", title="Alert", severity=severity)
        if with_tui:
            assert tui is not None
            tui.notify.assert_called_once_with("Hello", title="Alert", severity=severity)

    @pytest.mark.parametrize(
        "with_tui",
        [
            pytest.param(False, id="no-tui"),
            pytest.param(True, id="with-tui"),
        ],
    )
    def test_mount_widget(self, with_tui: bool):
        """Test mount_widget() is a no-op without TUI, calls TUI.mount_widget with TUI."""
        ctx = TuiContext()
        tui = MagicMock(spec=TuiApp) if with_tui else None
        ctx.tui = tui
        widget = cast("Widget", object())
        ctx.mount_widget(widget)
        if with_tui:
            assert tui is not None
            tui.mount_widget.assert_called_once_with(widget)

    @pytest.mark.parametrize(
        "with_tui,content",
        [
            pytest.param(False, "status text", id="no-tui-string"),
            pytest.param(False, None, id="no-tui-none"),
            pytest.param(True, "status text", id="with-tui-string"),
            pytest.param(True, None, id="with-tui-none"),
        ],
    )
    def test_set_status_above(self, with_tui: bool, content: str | None):
        """Test set_status_above() is a no-op without TUI, delegates to TUI with TUI."""
        ctx = TuiContext()
        tui = MagicMock(spec=TuiApp) if with_tui else None
        ctx.tui = tui
        ctx.set_status_above(content)
        if with_tui:
            assert tui is not None
            tui.set_status_above.assert_called_once_with(content)

    def test_get_tui_context_default(self, reset_context):
        """get_tui_context() should return a default context."""
        ctx = get_tui_context()
        assert isinstance(ctx, TuiContext)
        assert ctx.is_tui is False

    def test_set_and_get_tui_context(self, reset_context):
        """set_tui_context() should update the current context."""
        custom_ctx = TuiContext()
        custom_ctx.tui = MagicMock(spec=TuiApp)
        set_tui_context(custom_ctx)

        ctx = get_tui_context()
        assert ctx is custom_ctx
        assert ctx.is_tui is True


class TestTuiOption:
    """Tests for TuiOption derived option."""

    @pytest.mark.parametrize(
        "with_tui,expected_is_tui",
        [
            pytest.param(False, False, id="cli-mode"),
            pytest.param(True, True, id="tui-mode"),
        ],
    )
    def test_tui_option_injection(self, reset_context, with_tui: bool, expected_is_tui: bool):
        """TuiOption injects the current context based on TUI mode."""
        cli = Cli(description="Test")
        captured_ctx = None

        @cli.command(cmd="test")
        def test_cmd(ctx: TuiContext = TuiOption()):
            nonlocal captured_ctx
            captured_ctx = ctx

        if with_tui:
            tui_ctx = TuiContext()
            tui_ctx.tui = MagicMock(spec=TuiApp)
            set_tui_context(tui_ctx)

        cli._group.run_with_args("test")

        assert captured_ctx is not None
        assert isinstance(captured_ctx, TuiContext)
        assert captured_ctx.is_tui is expected_is_tui

    def test_tui_option_with_other_args(self, reset_context):
        """TuiOption works alongside other arguments."""
        cli = Cli(description="Test")
        captured: dict[str, object] = {}

        @cli.command(cmd="greet")
        def greet(
            name: str = Option(..., help="Name"),
            ctx: TuiContext = TuiOption(),
        ):
            captured["name"] = name
            captured["ctx"] = ctx

        cli._group.run_with_args("greet", "Alice")

        assert captured["name"] == "Alice"
        assert isinstance(captured["ctx"], TuiContext)

    def test_get_tui_context_inside_command(self, reset_context):
        """get_tui_context() works inside command functions."""
        cli = Cli(description="Test")
        captured_ctx = None

        @cli.command(cmd="test")
        def test_cmd():
            nonlocal captured_ctx
            captured_ctx = get_tui_context()

        cli._group.run_with_args("test")

        assert captured_ctx is not None
        assert isinstance(captured_ctx, TuiContext)


class TestGetCommandForPath:
    @pytest.mark.parametrize(
        "path,expected_type,expected_name",
        [
            pytest.param("hello", Command, "hello", id="simple-command"),
            pytest.param("HELLO", Command, "hello", id="case-insensitive"),
            pytest.param("/hello", Command, "hello", id="with-leading-slash"),
            pytest.param("stats", CommandGroup, "stats", id="command-group"),
            pytest.param("stats:uploads", Command, "uploads", id="nested-command"),
            pytest.param("stats:UPLOADS", Command, "uploads", id="nested-case-insensitive"),
            pytest.param("nonexistent", type(None), None, id="nonexistent"),
            pytest.param("stats:nonexistent", type(None), None, id="nested-nonexistent"),
        ],
    )
    def test_get_command_for_path(self, cli_with_subcommands, path, expected_type, expected_name):
        """Test that get_command_for_path resolves command paths correctly."""
        result = get_command_for_path(cli_with_subcommands.group, path)
        assert isinstance(result, expected_type)
        if expected_name is not None:
            assert result is not None
            assert result.name == expected_name


class TestCommandSuggester:
    @pytest.mark.parametrize(
        "query,expected_paths",
        [
            pytest.param("", ["/help", "/tui-reload", "/greet", "/hello", "/noargs", "/stats"], id="cmd-empty"),
            pytest.param("hel", ["/help", "/hello"], id="cmd-partial"),
            pytest.param("tui", ["/tui-reload"], id="cmd-tui-reload"),
            pytest.param("hello", ["/hello"], id="cmd-exact"),
            pytest.param("stats", ["/stats"], id="cmd-group"),
            pytest.param("xyz", [], id="cmd-no-match"),
            pytest.param("stats:", {"/stats:downloads", "/stats:uploads"}, id="sub-all"),
            pytest.param("stats:up", {"/stats:uploads"}, id="sub-partial"),
            pytest.param("stats:downloads", {"/stats:downloads"}, id="sub-exact"),
            pytest.param("stats:xyz", set(), id="sub-no-match"),
            pytest.param("hello:", set(), id="sub-not-a-group"),
        ],
    )
    def test_get_suggestions(self, cli_with_subcommands, query, expected_paths):
        """Test that suggestion functions return matching commands/subcommands."""
        if ":" in query:
            suggestions = get_subcommand_suggestions(cli_with_subcommands.group, query)
            paths = {s[0] for s in suggestions}
        else:
            commands = list(cli_with_subcommands.group.commands.values())
            suggestions = get_command_suggestions(commands, query)
            paths = [s[0] for s in suggestions]
        assert paths == expected_paths

    @pytest.mark.parametrize(
        "value,current_suggestions,expected",
        [
            pytest.param("hello", [], None, id="no-slash-prefix"),
            pytest.param("/", [], None, id="slash-only"),
            pytest.param("/  ", [], None, id="slash-with-spaces"),
            pytest.param("/hello", ["/hello", "/help"], None, id="multiple-suggestions"),
            pytest.param("/noargs", [], None, id="command-without-args"),
            pytest.param("/stats ", [], None, id="group-with-space"),
            pytest.param("/nonexistent", [], None, id="nonexistent-command"),
            pytest.param("/nonexistent:", [], None, id="invalid-colon-path"),
            pytest.param("/stats", [], "/stats:downloads", id="group-first-subcommand"),
            pytest.param("/stats:", [], "/stats:downloads", id="colon-first-subcommand"),
            pytest.param("/hello", [], "/hello <name>", id="command-positional-arg"),
            pytest.param("/hello ", [], "/hello <name>", id="command-space-positional-arg"),
            pytest.param("/stats:downloads", [], "/stats:downloads <path>", id="nested-positional-arg"),
            pytest.param("/stats:downloads ", [], "/stats:downloads <path>", id="nested-space-positional-arg"),
        ],
    )
    @pytest.mark.asyncio
    async def test_get_suggestion(self, mock_app, value, current_suggestions, expected):
        """Test get_suggestion returns the expected completion or None."""
        mock_app.suggestions.items = current_suggestions
        suggester = CommandSuggester(mock_app)
        result = await suggester.get_suggestion(value)
        assert result == expected


class TestGetCommandHelp:
    @pytest.mark.parametrize(
        "cmd_name,expected_fragments",
        [
            pytest.param("hello", ["Usage: /hello <name>", "Arguments:", "<name> (str)"], id="positional-arg"),
            pytest.param("noargs", ["Usage: /noargs"], id="no-args"),
            pytest.param("greet", ["Usage: /greet <name>", "Options:", "--loud, -l"], id="keyword-arg"),
        ],
    )
    def test_command_help(self, cli_with_subcommands, cmd_name, expected_fragments):
        """Test get_command_help output for various command types."""
        cmd = cli_with_subcommands.group.commands[cmd_name]
        result = str(get_command_help(cmd))
        for fragment in expected_fragments:
            assert fragment in result

    def test_command_group_help(self, cli_with_subcommands):
        """Test get_command_help output for CommandGroup."""
        group = cli_with_subcommands.group.commands["stats"]
        result = str(get_command_help(group))
        assert "Usage: /stats:<subcommand>" in result
        assert "Subcommands:" in result
        assert "uploads" in result
        assert "downloads" in result

    def test_required_keyword_arg(self):
        """Test get_command_help displays required keyword args correctly."""
        cli = Cli(description="Test")

        @cli.command(cmd="test")
        def test_cmd(name: str = Option(..., "-n", "--name", help="Required name")):
            pass

        cmd = cli.group.commands["test"]
        result = str(get_command_help(cmd))
        assert "-n <value>" in result
        assert "*required" in result

    def test_secret_default_is_masked(self):
        """Secret defaults must not be shown in clear text in the help panel."""
        cli = Cli(description="Test")

        @cli.command(cmd="test")
        def test_cmd(token: Secret = Option("sk-REAL-SECRET-123", "--token")):
            pass

        cmd = cli.group.commands["test"]
        result = str(get_command_help(cmd))
        assert "sk-REAL-SECRET-123" not in result
        assert "default: ******" in result

    @pytest.mark.parametrize(
        "annotation,expected_type",
        [
            pytest.param("str | int", "str | int", id="union"),
            pytest.param("str | None", "str", id="optional"),
        ],
    )
    def test_union_type_formatting(self, annotation, expected_type):
        """Test get_command_help formats union types correctly."""
        cli = Cli(description="Test")
        # Use exec to dynamically create command with different type annotations
        exec(
            f"""
@cli.command(cmd="test")
def test_cmd(value: {annotation} = Option(..., help="A value")):
    pass
""",
            {"cli": cli, "Option": Option},
        )
        cmd = cli.group.commands["test"]
        result = str(get_command_help(cmd))
        assert f"({expected_type})" in result


class TestTuiSnapshots:
    """Visual regression tests using pytest-textual-snapshot."""

    @pytest.mark.parametrize(
        "press",
        [
            pytest.param([], id="initial"),
            pytest.param(["/"], id="suggestions"),
            pytest.param(["/", "h"], id="filtered"),
            pytest.param(["/", "down", "down"], id="selection"),
            pytest.param(["ctrl+c"], id="exit-hint"),
        ],
    )
    def test_snapshot(self, snap_compare, press):
        """Snapshot tests for various UI states."""
        assert snap_compare("tui_app.py", press=press, terminal_size=(80, 24))

    @pytest.mark.parametrize(
        "command",
        [
            pytest.param("/add 2 3", id="command"),
            pytest.param("/help", id="help"),
        ],
    )
    def test_snapshot_after_command(self, snap_compare, command):
        """Snapshot tests after executing commands."""

        async def run_before(pilot):
            from textual.widgets import Input

            inp = pilot.app.query_one(Input)
            inp.value = command
            await pilot.press("enter")
            await pilot.pause()

        assert snap_compare("tui_app.py", run_before=run_before, terminal_size=(80, 24))


class TestTuiCli:
    """Tests for TuiCli class."""

    @pytest.mark.parametrize(
        "args, expected_initial_input",
        [
            pytest.param(["/chat:send", "Hello"], "/chat:send Hello", id="subcommand-syntax"),
            pytest.param(["/models"], "/models", id="command-syntax"),
            pytest.param(["chat:send", "Hello"], "/chat:send Hello", id="no-leading-slash"),
            pytest.param(["//models"], "/models", id="double-slash-stripped"),
        ],
    )
    def test_run_builds_initial_input(self, sample_cli, args, expected_initial_input):
        """Test that TuiCli.run() builds correct initial_input from args."""
        from piou.tui.cli import TuiCli
        from unittest.mock import patch, MagicMock

        tui_cli = TuiCli(sample_cli)
        captured_initial_input = None

        def mock_get_app(initial_input=None, css=None, css_path=None):
            nonlocal captured_initial_input
            captured_initial_input = initial_input
            mock_app = MagicMock()
            mock_app.run = MagicMock()
            return mock_app

        with patch.object(tui_cli, "get_app", side_effect=mock_get_app):
            tui_cli.run(*args)

        assert captured_initial_input == expected_initial_input

    @pytest.mark.parametrize(
        "argv, expected_initial_input",
        [
            pytest.param(["cli", "--tui"], None, id="no-args"),
            pytest.param(["cli", "hello", "world", "--tui"], "/hello world", id="with-args"),
            pytest.param(["cli", "hello", "--tui-inline"], "/hello", id="inline"),
            pytest.param(["cli", "hello", "--tui-reload"], "/hello", id="reload"),
        ],
    )
    def test_tui_flag_forwards_args(self, sample_cli, argv, expected_initial_input, monkeypatch):
        """--tui flag in CLI args should forward remaining args as initial_input prefill."""
        from piou.tui.cli import TuiCli
        from unittest.mock import patch

        monkeypatch.setattr(sys, "argv", argv)
        captured_initial_input = "NOT_SET"

        def mock_get_app(self_tui, initial_input=None, css=None, css_path=None):
            nonlocal captured_initial_input
            captured_initial_input = initial_input
            mock_app = MagicMock()
            mock_app.run = MagicMock()
            return mock_app

        with patch.object(TuiCli, "get_app", mock_get_app):
            sample_cli.run()

        assert captured_initial_input == expected_initial_input


@pytest.fixture
def choices_cli():
    """Create a CLI with Literal/choices options for value completion testing."""
    cli = Cli(description="Test CLI")

    @cli.command(cmd="format", help="Format text")
    def format_text(
        text: str = Option(..., help="Text to format"),
        style: Literal["upper", "lower", "title"] = Option("title", "-s", "--style", help="Style"),
    ):
        pass

    @cli.command(cmd="deploy", help="Deploy app")
    def deploy(
        env: str = Option("dev", "-e", "--env", help="Environment", choices=["dev", "staging", "prod"]),
        verbose: bool = Option(False, "-v", "--verbose", help="Verbose"),
        flag: bool = Option(False, "--flag/--no-flag", help="Toggle"),
    ):
        pass

    @cli.command(cmd="hidden", help="Hidden choices")
    def hidden(
        secret: str = CommandOption(  # ty: ignore[invalid-parameter-default]  # piou resolves the default at runtime
            default="a",
            keyword_args=("-s", "--secret"),
            help="Secret",
            choices=["a", "b"],
            hide_choices=True,
        ),
    ):
        pass

    @cli.command(cmd="noopt", help="Positional only")
    def noopt(name: str = Option(..., help="Name")):
        pass

    return cli


@pytest.fixture
def picker_app():
    """Create a minimal app with a ValuePicker for testing."""
    from textual.app import App, ComposeResult

    class _App(App):
        def compose(self) -> ComposeResult:
            yield ValuePicker(col_size=3)

    return _App()


class TestValuePicker:
    @pytest.mark.parametrize(
        "values,index,expected_has,expected_val",
        [
            pytest.param([], -1, False, None, id="empty"),
            pytest.param(["a", "b"], 0, True, "a", id="first"),
            pytest.param(["a", "b"], 1, True, "b", id="second"),
            pytest.param(["a", "b"], -1, False, None, id="no-selection"),
            pytest.param(["a", "b"], 5, True, None, id="out-of-bounds"),
        ],
    )
    def test_selection_properties(self, values, index, expected_has, expected_val):
        picker = ValuePicker()
        picker.values = values
        picker.selected_index = index
        assert picker.has_selection is expected_has
        assert picker.selected_value == expected_val

    @pytest.mark.parametrize(
        "values,expected_grid_cols,expected_count",
        [
            pytest.param([], 0, 0, id="empty"),
            pytest.param(["a", "b", "c"], 0, 3, id="small-list"),
            pytest.param(["a", "b", "c", "d", "e"], 2, 5, id="grid-mode"),
        ],
    )
    async def test_set_values(self, picker_app, values, expected_grid_cols, expected_count):
        async with picker_app.run_test():
            picker = picker_app.query_one(ValuePicker)
            picker.set_values(values)
            assert len(picker.query(".vp-item")) == expected_count
            assert picker._grid_cols == expected_grid_cols
            assert picker.display is bool(values)
            assert picker.selected_index == (0 if values else -1)

    async def test_clear(self, picker_app):
        async with picker_app.run_test() as pilot:
            picker = picker_app.query_one(ValuePicker)
            picker.set_values(["a", "b", "c"])
            picker.clear()
            await pilot.pause()
            assert picker.values == []
            assert picker.selected_index == -1
            assert picker.display is False
            assert len(picker.query(".vp-item")) == 0

    @pytest.mark.parametrize(
        "values,col_size,keys,expected_index,expected_value",
        [
            pytest.param(["a", "b", "c"], 10, ["down"], 1, "b", id="down"),
            pytest.param(["a", "b", "c"], 10, ["down", "down", "down"], 0, "a", id="down-wrap"),
            pytest.param(["a", "b", "c"], 10, ["up"], 2, "c", id="up-wrap"),
            pytest.param(["a", "b", "c"], 10, ["down", "up"], 0, "a", id="down-up"),
            pytest.param(["a", "b", "c", "d", "e"], 3, ["right"], 1, None, id="grid-right"),
            pytest.param(["a", "b", "c", "d", "e"], 3, ["left"], 4, None, id="grid-left-wrap"),
        ],
    )
    async def test_navigate(self, picker_app, values, col_size, keys, expected_index, expected_value):
        async with picker_app.run_test():
            picker = picker_app.query_one(ValuePicker)
            picker.col_size = col_size
            picker.set_values(values)
            result = None
            for key in keys:
                result = picker.navigate(key)
            assert picker.selected_index == expected_index
            if expected_value is not None:
                assert result == expected_value
            # Verify highlight matches selected_index
            for i, item in enumerate(picker.query(".vp-item")):
                assert item.has_class("vp-selected") == (i == expected_index)

    def test_navigate_empty(self):
        picker = ValuePicker()
        assert picker.navigate("down") is None
        assert picker.navigate("up") is None


class TestParseOptionContext:
    @pytest.mark.parametrize(
        "cmd_name,args_text,expected",
        [
            pytest.param(
                "format",
                "hello -s up",
                ("style", "up", "hello -s "),
                id="flag-with-partial",
            ),
            pytest.param(
                "format",
                "hello -s ",
                ("style", "", "hello -s "),
                id="flag-with-trailing-space",
            ),
            pytest.param(
                "deploy",
                "-e ",
                ("env", "", "-e "),
                id="choices-trailing-space",
            ),
            pytest.param(
                "deploy",
                "-e st",
                ("env", "st", "-e "),
                id="choices-partial",
            ),
            pytest.param(
                "deploy",
                "-v",
                None,
                id="bool-flag-no-context",
            ),
            pytest.param(
                "deploy",
                "--no-flag",
                None,
                id="negative-flag-no-context",
            ),
            pytest.param(
                "deploy",
                "--unknown val",
                None,
                id="unknown-flag",
            ),
            pytest.param(
                "noopt",
                "hello",
                None,
                id="positional-only",
            ),
            pytest.param(
                "format",
                "hello",
                None,
                id="no-flag-typed",
            ),
            pytest.param(
                "hidden",
                "-s ",
                None,
                id="hide-choices",
            ),
            pytest.param(
                "deploy",
                "-v -e pr",
                ("env", "pr", "-v -e "),
                id="bool-then-value-flag",
            ),
        ],
    )
    def test_parse_option_context(self, choices_cli, cmd_name, args_text, expected):
        cmd = choices_cli.group.commands[cmd_name]
        result = parse_option_context(cmd, args_text)
        if expected is None:
            assert result is None
        else:
            assert result is not None
            exp_name, exp_partial, exp_prefix = expected
            assert result.option.name == exp_name
            assert result.partial == exp_partial
            assert result.prefix == exp_prefix


class TestGetValueSuggestions:
    @pytest.mark.parametrize(
        "choices,partial,case_sensitive,expected",
        [
            pytest.param(
                ["upper", "lower", "title"],
                "up",
                True,
                [("upper", "")],
                id="prefix-filter",
            ),
            pytest.param(
                ["upper", "lower", "title"],
                "",
                True,
                [("upper", ""), ("lower", ""), ("title", "")],
                id="empty-partial-all",
            ),
            pytest.param(
                ["Upper", "Lower"],
                "up",
                False,
                [("Upper", "")],
                id="case-insensitive",
            ),
            pytest.param(
                ["upper", "lower"],
                "x",
                True,
                [],
                id="no-match",
            ),
        ],
    )
    @pytest.mark.asyncio
    async def test_get_value_suggestions(self, choices, partial, case_sensitive, expected):
        opt = CommandOption(default="x")
        opt._data_type = str
        opt.choices = choices
        opt.case_sensitive = case_sensitive
        ctx = OptionContext(option=opt, partial=partial, prefix="")
        result = await get_value_suggestions(ctx)
        assert result == expected


class TestExtractDroppedPaths:
    """The pure file-path detection behind the drop hook."""

    def test_single_file_uri(self, tmp_path):
        from piou.tui.app import _extract_dropped_paths

        f = tmp_path / "a.png"
        f.write_bytes(b"x")
        assert _extract_dropped_paths(f"file://{f}") == [f]

    def test_plain_existing_path(self, tmp_path):
        from piou.tui.app import _extract_dropped_paths

        f = tmp_path / "a.txt"
        f.write_text("x")
        assert _extract_dropped_paths(str(f)) == [f]

    def test_multiple_file_uris(self, tmp_path):
        from piou.tui.app import _extract_dropped_paths

        a = tmp_path / "a.txt"
        a.write_text("a")
        b = tmp_path / "b.txt"
        b.write_text("b")
        assert _extract_dropped_paths(f"file://{a} file://{b}") == [a, b]

    def test_percent_encoded_uri(self, tmp_path):
        from piou.tui.app import _extract_dropped_paths

        f = tmp_path / "a b.txt"
        f.write_text("x")
        uri = "file://" + str(f).replace(" ", "%20")
        assert _extract_dropped_paths(uri) == [f]

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("", id="empty"),
            pytest.param("   ", id="whitespace"),
            pytest.param("hello world", id="prose"),
            pytest.param("it's a paste", id="unbalanced-quote"),
            pytest.param("/no/such/file/xyz.png", id="nonexistent"),
        ],
    )
    def test_returns_none(self, text):
        from piou.tui.app import _extract_dropped_paths

        assert _extract_dropped_paths(text) is None

    def test_mixed_file_and_text_returns_none(self, tmp_path):
        from piou.tui.app import _extract_dropped_paths

        f = tmp_path / "a.txt"
        f.write_text("x")
        assert _extract_dropped_paths(f"file://{f} not-a-file") is None


class TestAttachments:
    """The paste hook, tray, and Ctrl+U clear wired through TuiApp."""

    async def test_drop_dispatches_paths_without_inserting(self, tui_state, tmp_path):
        from textual.events import Paste
        from piou.tui.app import PromptInput

        f = tmp_path / "doc.txt"
        f.write_text("hi")
        received: list[list[Path]] = []

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            app.register_paste_handler(received.append)
            inp = app.query_one(PromptInput)
            inp.post_message(Paste(f"file://{f}"))
            await pilot.pause()

            assert received == [[f]]
            assert inp.value == ""

    async def test_normal_paste_still_inserts_text(self, tui_state):
        from textual.events import Paste
        from piou.tui.app import PromptInput

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            inp = app.query_one(PromptInput)
            inp.focus()
            inp.post_message(Paste("just text"))
            await pilot.pause()

            assert inp.value == "just text"

    async def test_set_attachments_show_hide(self, tui_state):
        from textual.widgets import Static

        app = TuiApp(state=tui_state)
        async with app.run_test():
            tray = app.query_one("#attachment-tray", Static)
            assert tray.display is False

            app.set_attachments("📎 foo.txt")
            assert tray.display is True

            app.set_attachments(None)
            assert tray.display is False

    async def test_ctrl_u_clears_only_when_tray_visible(self, tui_state):
        cleared: list[bool] = []

        app = TuiApp(state=tui_state)
        async with app.run_test() as pilot:
            app.register_attachment_clear(lambda: cleared.append(True))

            await pilot.press("ctrl+u")
            await pilot.pause()
            assert cleared == []

            app.set_attachments("📎 foo.txt")
            await pilot.press("ctrl+u")
            await pilot.pause()
            assert cleared == [True]
