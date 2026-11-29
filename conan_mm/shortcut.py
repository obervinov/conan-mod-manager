"""Desktop / Start menu shortcuts for the single-file exe (Windows only).

The exe has no installer, so nothing else creates them. A shortcut is written through the WScript.Shell
COM object from PowerShell, so no extra Python package is needed. Paths go in environment variables,
never into the script text, so quotes or spaces in them cannot break it.
"""
import os
import subprocess
import sys
from pathlib import Path

NAME = "Conan Exiles Mod Manager.lnk"
PLACES = ("Desktop", "Programs")  # [Environment]::GetFolderPath names: desktop (OneDrive-aware), Start menu

_PS = (
    "$ErrorActionPreference='Stop';"
    "$sh=New-Object -ComObject WScript.Shell;"
    "foreach($p in $env:CMM_PLACES.Split(',')){"
    "$dir=[Environment]::GetFolderPath($p);"
    "$l=$sh.CreateShortcut((Join-Path $dir $env:CMM_NAME));"
    "$l.TargetPath=$env:CMM_TARGET;"
    "$l.WorkingDirectory=Split-Path -Parent $env:CMM_TARGET;"
    "$l.IconLocation=$env:CMM_TARGET+',0';"
    "$l.Description='Conan Exiles Mod Manager';"
    "$l.Save();"
    "Write-Output (Join-Path $dir $env:CMM_NAME)}"
)


def target():
    """The exe to point at, or None when running from source (a shortcut to python.exe is no use)."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        return Path(sys.executable)
    return None


def build_command(exe, places=PLACES):
    """(argv, env) for the PowerShell call; split out so it can be checked without Windows."""
    env = dict(os.environ, CMM_TARGET=str(exe), CMM_NAME=NAME, CMM_PLACES=",".join(places))
    argv = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS]
    return argv, env


def create(exe, places=PLACES):
    """Writes the shortcuts, returns the list of .lnk paths. Raises OSError with PowerShell's message."""
    argv, env = build_command(exe, places)
    try:
        r = subprocess.run(argv, env=env, capture_output=True, text=True, errors="replace", timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        raise OSError(str(e)) from e
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip()
                      else f"powershell exit {r.returncode}")
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]
