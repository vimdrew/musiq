"""`musiq.cli` must not pull the heavy download/tag stack at import time.

yt-dlp, ytmusicapi and bs4 are only needed once a download or embed scrape
actually runs; importing them for ``--help`` or a non-download command is
pure startup cost. Each check runs in a fresh interpreter so modules loaded
by other tests can't mask a regression.
"""

import subprocess
import sys
import unittest

_HEAVY = ("yt_dlp", "ytmusicapi", "bs4")
_PROBE = (
    "print('HEAVY=' + ','.join(sorted("
    "m for m in %r if m in sys.modules)))" % (_HEAVY,)
)


class LazyImportTest(unittest.TestCase):
    def _run(self, setup: str) -> str:
        code = "import sys\n" + setup + "\n" + _PROBE + "\n"
        proc = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for line in reversed(proc.stdout.splitlines()):
            if line.startswith("HEAVY="):
                return line[len("HEAVY="):]
        self.fail(f"probe produced no marker; stdout={proc.stdout!r}")

    def test_importing_cli_does_not_load_heavy_modules(self):
        self.assertEqual(self._run("import musiq.cli"), "")

    def test_help_does_not_load_heavy_modules(self):
        setup = (
            "from musiq.cli import cli\n"
            "try:\n"
            "    cli(['--help'])\n"
            "except SystemExit:\n"
            "    pass"
        )
        self.assertEqual(self._run(setup), "")

    def test_importing_pipeline_modules_does_not_load_heavy_modules(self):
        setup = (
            "import musiq.downloader, musiq.youtube, musiq.ytmusic, "
            "musiq.spotify, musiq.tagger"
        )
        self.assertEqual(self._run(setup), "")


if __name__ == "__main__":
    unittest.main()
