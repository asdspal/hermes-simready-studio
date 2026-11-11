"""Registration: four tools, one hook, one command, positional signatures."""

import simready as plugin


class _Recorder:
    """Stub ctx: record every registration call instead of invoking the host."""

    def __init__(self):
        self.tools = []
        self.hooks = []
        self.commands = []

    def register_tool(self, name, toolset, schema, handler, description=""):
        self.tools.append((name, toolset, schema, handler, description))

    def register_hook(self, hook_name, callback):
        self.hooks.append((hook_name, callback))

    def register_command(self, name, handler, description=""):
        self.commands.append((name, handler, description))


def test_registers_four_tools_hook_and_command():
    ctx = _Recorder()
    plugin.register(ctx)

    names = {t[0] for t in ctx.tools}
    assert names == {
        "simready_search",
        "simready_inspect",
        "simready_compose",
        "simready_upgrade",
    }
    assert all(t[1] == "simready_studio" for t in ctx.tools)
    # Positional signature: first four args are positional.
    assert all(len(t) == 5 for t in ctx.tools)
    assert ctx.hooks == [("pre_tool_call", plugin.guard.pre_tool_call)]
    assert len(ctx.commands) == 1
    assert ctx.commands[0][0] == "simready"


def test_command_registration_and_output():
    ctx = _Recorder()
    plugin.register(ctx)
    out = plugin.COMMAND_HANDLER()
    lines = out.splitlines()
    assert len(lines) == 6
    assert "SimReady Studio — four tools and one view:" in lines[0]
    assert "simready_search" in lines[1]
    assert "simready_inspect" in lines[2]
    assert "simready_compose" in lines[3]
    assert "simready_upgrade" in lines[4]
    assert "Open /simready-studio" in lines[5]


def test_import_and_register_budget():
    import subprocess
    import sys
    import time

    start = time.perf_counter()
    import simready  # noqa: F401  (import must not pull pxr at module scope)

    ctx = _Recorder()
    plugin.register(ctx)
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert elapsed_ms < 200, elapsed_ms

    # Importing the plugin must not pull pxr into the process (R-075, R-016):
    # verified in a fresh subprocess so earlier tests cannot contaminate it.
    code = "import simready; import sys; assert 'pxr' not in sys.modules"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
