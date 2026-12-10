import json
import os
import pty
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "plugins" / "warp" / "scripts"
# Warp keeps 16 fields of an OSC sequence; the body starts at the 4th.
OSC = re.compile(rb"\x1b\]777;notify;warp://cli-agent;(.*?)\x07", re.S)
# Stands in for Codex: owns the terminal and runs each hook detached, with its output captured.
CODEX = """
import subprocess, sys
for line in sys.stdin.buffer:
    hook = subprocess.run([sys.argv[1]], input=line, capture_output=True, start_new_session=True, timeout=10)
    if hook.returncode or hook.stdout or hook.stderr:
        print("HOOK", hook, flush=True)
"""


class BackgroundShellsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = {key: value for key, value in os.environ.items() if key != "CLAUDECODE"}
        env.update(
            PLUGIN_DATA=str(Path(self.temp.name) / "data"),
            WARP_CLIENT_VERSION="v0.2026.09.29.08.29.dev_00",
            WARP_CLI_AGENT_PROTOCOL_VERSION="1",
        )
        read_end, self.stops = os.pipe()
        self.codex, self.terminal = pty.fork()
        if self.codex == 0:
            os.dup2(read_end, 0)
            os.execve(sys.executable, [sys.executable, "-c", CODEX, str(SCRIPTS / "on-stop.sh")], env)
        os.close(read_end)
        self.output = b""
        self.addCleanup(os.close, self.terminal)
        self.addCleanup(self.quit_codex)

    def quit_codex(self):
        if self.codex:
            os.kill(self.codex, signal.SIGKILL)
            os.waitpid(self.codex, 0)
            self.codex = 0

    def start(self, *args):
        process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.end, process)
        return process

    def end(self, process):
        process.kill()
        process.wait()

    def stop(self, *terminals):
        stop = {
            "session_id": "test-session",
            "cwd": "/tmp/test",
            "last_assistant_message": "done",
            "background_terminals": [{"command": c, "os_pid": p and p.pid} for c, p in terminals],
        }
        os.write(self.stops, json.dumps(stop).encode() + b"\n")

    def events(self, seconds):
        deadline = time.time() + seconds
        while time.time() < deadline:
            if select.select([self.terminal], [], [], 0.1)[0]:
                self.output += os.read(self.terminal, 65536)
        self.assertNotIn(b"HOOK", self.output)
        bodies = [b";".join(body.split(b";")[:13]) for body in OSC.findall(self.output)]
        self.output = b""
        return [(e["event"], e["background_shells"]) for e in map(json.loads, bodies)]

    def listening_server(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        # The shell stays the parent, so the port belongs to a descendant of the reported PID.
        server = self.start("/bin/sh", "-c", f"{sys.executable} -m http.server {port} --bind 127.0.0.1; true")
        self.addCleanup(subprocess.run, ["pkill", "-f", f"http.server {port} "])
        for _ in range(100):
            with socket.socket() as client:
                if client.connect_ex(("127.0.0.1", port)) == 0:
                    return server
            time.sleep(0.1)
        self.fail("server did not start")

    def test_list_follows_each_exit(self):
        server, job = self.listening_server(), self.start("sleep", "60")
        command = "sleep 60" + "; echo x" * 20
        self.stop((command, job), ("serve", server))
        job_item = {"command": command, "is_service": False}
        server_item = {"command": "serve", "is_service": True}
        self.assertEqual(self.events(3), [("stop", [job_item, server_item])])
        self.end(job)
        self.assertEqual(self.events(3), [("background_shells_changed", [server_item])])
        self.end(server)
        self.assertEqual(self.events(3), [("background_shells_changed", [])])
        self.assertEqual(self.events(2), [])

    def test_stop_without_shells_clears_the_list(self):
        self.stop(("remote", None))
        self.assertEqual(self.events(3), [("stop", [])])

    def test_next_stop_replaces_the_watcher(self):
        job = self.start("sleep", "60")
        self.stop(("sleep 60", job))
        self.stop(("sleep 60", job))
        self.assertEqual([event for event, _ in self.events(4)], ["stop", "stop"])
        self.end(job)
        self.assertEqual(self.events(3), [("background_shells_changed", [])])

    def test_watcher_ends_with_codex(self):
        job = self.start("sleep", "60")
        self.stop(("sleep 60", job))
        self.assertEqual(len(self.events(3)), 1)
        watcher = (Path(self.temp.name) / "data" / "test-session.watcher").read_text().strip()
        group = ["pgrep", "-g", watcher]
        self.assertEqual(subprocess.run(group, stdout=subprocess.DEVNULL).returncode, 0)
        self.quit_codex()
        time.sleep(2.5)
        self.assertEqual(subprocess.run(group, stdout=subprocess.DEVNULL).returncode, 1)


if __name__ == "__main__":
    unittest.main()
