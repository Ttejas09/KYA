"""One Chromium per agent run, launched by us so every framework drives the same kind of browser.

How it works: Playwright's own Chromium starts with a fresh profile inside the run's folder,
its traffic sent through the egress proxy and its DevTools port opened for the frameworks. Each
framework then connects over CDP through the mimicry relay. Frameworks built on Playwright
(Playwright MCP, Midscene) normally launch Chromium with `--enable-automation`, which makes
`navigator.webdriver` true; we pass the same flag for them, so each keeps its own fingerprint.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.async_api import async_playwright

PLAYWRIGHT_FLAGS = ["--enable-automation"]  # what Playwright adds when it launches Chromium
WINDOW = "--window-size=1280,900"
# Chromium slows or pauses a page whose window is minimised, covered by another window, or on a
# locked screen; agent runs then stalled until their 45-minute timeout. Playwright and
# browser-use both pass these three when they launch Chromium themselves, so adding them keeps
# each framework's usual browser. Pages can't see them.
KEEP_AWAKE = [
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
]


class Chromium:
    def __init__(self, folder: Path, flags: list[str]):
        self.folder, self.flags = folder, flags
        self.profile = folder / "browser-profile"
        self.process: subprocess.Popen | None = None

    async def start(self) -> int:
        """Launch and return the DevTools port Chromium chose."""
        async with async_playwright() as playwright:
            executable = playwright.chromium.executable_path
        # a new folder every time: a crashed run's profile may still be locked by its processes
        self.profile = Path(tempfile.mkdtemp(prefix="browser-profile-", dir=self.folder))
        command = [
            executable,
            f"--user-data-dir={self.profile}",
            "--remote-debugging-port=0",
            "--no-first-run",
            "--no-default-browser-check",
            WINDOW,
            *KEEP_AWAKE,
            *self.flags,
        ]
        if os.environ.get("KYA_AGENT_HEADLESS") == "1":  # tests only; batches run in windows
            command.append("--headless=new")
        self.process = subprocess.Popen(
            [*command, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        port_file = self.profile / "DevToolsActivePort"
        deadline = time.monotonic() + 30
        while not port_file.is_file() or not port_file.read_text().strip():
            if self.process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Chromium did not start")
            time.sleep(0.1)
        return int(port_file.read_text().splitlines()[0])

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            if os.name == "nt":  # Chromium's renderers are child processes: end the whole tree
                subprocess.run(
                    ["taskkill", "/PID", str(self.process.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                )
            else:
                self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        for _attempt in range(10):  # files are released a moment after the processes end
            shutil.rmtree(self.profile, ignore_errors=True)
            if not self.profile.exists():
                break
            time.sleep(0.5)
