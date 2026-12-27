"""run.sh first-run behaviour on a fresh Ubuntu, simulated with stub commands."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def find_bash():
    if sys.platform.startswith("win"):
        git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
        return str(git_bash) if git_bash.exists() else None
    return shutil.which("bash")


BASH = find_bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="bash not available")

FAKE_PYTHON3 = r"""#!/usr/bin/env bash
echo "python3 $*" >> "$FAKE_LOG"
if [ "$1" = "-c" ]; then
  case "$2" in *tkinter*) [ -f "$FAKE_STATE/tk" ] || exit 1 ;; esac
  exit 0
fi
if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then
  if [ -f "$FAKE_STATE/venv" ]; then
    mkdir -p "$3/bin" && cp "$FAKE_BIN/venvpython" "$3/bin/python" && chmod +x "$3/bin/python"
    exit 0
  fi
  mkdir -p "$3"
  echo "ensurepip is not available" >&2
  exit 1
fi
exit 0
"""

FAKE_SUDO = r"""#!/usr/bin/env bash
echo "sudo $*" >> "$FAKE_LOG"
case "$*" in *python3-venv*) touch "$FAKE_STATE/venv" ;; esac
case "$*" in *python3-tk*) touch "$FAKE_STATE/tk" ;; esac
exit 0
"""

FAKE_VENV_PYTHON = r"""#!/usr/bin/env bash
echo "venvpython $*" >> "$FAKE_LOG"
exit 0
"""


def run_script(tmp_path, tk_installed, venv_installed):
    work = tmp_path / "app"
    work.mkdir()
    shutil.copy(ROOT / "run.sh", work / "run.sh")
    shutil.copy(ROOT / "requirements.txt", work / "requirements.txt")
    fake_bin, state = tmp_path / "fakebin", tmp_path / "state"
    fake_bin.mkdir()
    state.mkdir()
    for name, body in (("python3", FAKE_PYTHON3), ("sudo", FAKE_SUDO), ("venvpython", FAKE_VENV_PYTHON)):
        (fake_bin / name).write_bytes(body.encode())
    if tk_installed:
        (state / "tk").touch()
    if venv_installed:
        (state / "venv").touch()
    log = tmp_path / "log.txt"
    log.touch()

    def posix(p):
        out = subprocess.run([BASH, "-c", 'cygpath -u "$1" 2>/dev/null || echo "$1"', "_", str(p)],
                             capture_output=True, text=True).stdout.strip()
        return out or str(p)

    env = dict(os.environ, FAKE_LOG=posix(log), FAKE_STATE=posix(state), FAKE_BIN=posix(fake_bin))
    cmd = f'chmod +x "{posix(fake_bin)}"/*; export PATH="{posix(fake_bin)}:$PATH"; bash "{posix(work / "run.sh")}"'
    proc = subprocess.run([BASH, "-c", cmd], env=env, capture_output=True, text=True, timeout=60)
    return proc, log.read_text()


def test_fresh_ubuntu_installs_tk_and_venv_then_launches(tmp_path):
    proc, log = run_script(tmp_path, tk_installed=False, venv_installed=False)
    assert proc.returncode == 0, proc.stderr
    assert "python3-tk" in log and "python3-venv" in log
    assert "venvpython -m ultraview" in log


def test_tk_present_but_venv_missing_still_installs_venv(tmp_path):
    proc, log = run_script(tmp_path, tk_installed=True, venv_installed=False)
    assert proc.returncode == 0, proc.stderr
    assert "python3-venv" in log
    assert "venvpython -m ultraview" in log


def test_everything_installed_needs_no_sudo(tmp_path):
    proc, log = run_script(tmp_path, tk_installed=True, venv_installed=True)
    assert proc.returncode == 0, proc.stderr
    assert "sudo" not in log
    assert "venvpython -m ultraview" in log
