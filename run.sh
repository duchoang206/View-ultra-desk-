#!/usr/bin/env bash
# UltraView launcher for Ubuntu / Debian.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[UltraView] Dang cai python3 (se hoi mat khau sudo)..."
  sudo apt update && sudo apt install -y python3
fi

need=()
python3 -c "import tkinter" >/dev/null 2>&1 || need+=(python3-tk)

# Ubuntu ships python3 without venv/pip support until python3-venv is installed,
# so the only reliable check is to try creating the environment.
if [ ! -x .venv/bin/python ] || ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
  echo "[UltraView] Lan dau chay: dang tao moi truong Python..."
  rm -rf .venv
  if ! python3 -m venv .venv >/dev/null 2>&1; then
    rm -rf .venv
    need+=(python3-venv)
  fi
fi

if [ ${#need[@]} -gt 0 ]; then
  echo "[UltraView] Can cai them: ${need[*]} (se hoi mat khau sudo)..."
  sudo apt update
  sudo apt install -y "${need[@]}"
fi

if [ ! -x .venv/bin/python ]; then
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
