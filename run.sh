#!/usr/bin/env bash
# UltraView launcher for Ubuntu / Debian.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[UltraView] Dang cai python3 (se hoi mat khau sudo)..."
  sudo apt update && sudo apt install -y python3
fi

if ! python3 -c "import tkinter, ensurepip" >/dev/null 2>&1; then
  echo "[UltraView] Can cai them python3-venv va python3-tk (se hoi mat khau sudo)..."
  sudo apt update
  sudo apt install -y python3-venv python3-tk
fi

if [ ! -x .venv/bin/python ] || ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
  echo "[UltraView] Lan dau chay: dang tao moi truong Python..."
  rm -rf .venv
  python3 -m venv .venv
fi

if ! cmp -s requirements.txt .venv/req.txt; then
  echo "[UltraView] Dang cai thu vien..."
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  cp requirements.txt .venv/req.txt
fi

if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
  echo "[UltraView] CANH BAO: Ubuntu dang chay Wayland."
  echo "[UltraView] Muon may nay DUOC XEM/DIEU KHIEN: dang xuat, bam banh rang o man hinh dang nhap, chon 'Ubuntu on Xorg'."
fi

exec .venv/bin/python -m ultraview "$@"
