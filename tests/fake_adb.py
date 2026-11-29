from revivo.engine.adb import CmdResult


class FakeAdb:
    """Returns canned output; key = longest prefix of the command."""

    def __init__(self, responses=None):
        self.responses = dict(responses or {})
        self.calls = []

    def shell(self, cmd, timeout=60):
        self.calls.append(cmd)
        best = None
        for key in self.responses:
            if cmd.startswith(key) and (best is None or len(key) > len(best)):
                best = key
        if best is None:
            return CmdResult(False, "unknown")
        val = self.responses[best]
        return val if isinstance(val, CmdResult) else CmdResult(True, val)
