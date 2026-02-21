#!/usr/bin/env python3
"""
Build script to create a standalone macOS executable for the Forth interpreter.

Prerequisites:
    pip install pyinstaller

Usage:
    python3 build_macos.py

This produces:
    dist/pyforth          — standalone macOS executable
"""

import subprocess
import sys
import os
import platform


def check_pyinstaller():
    """Ensure PyInstaller is installed."""
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])


def build():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    forth_script = os.path.join(script_dir, "forth.py")

    if not os.path.exists(forth_script):
        print(f"Error: {forth_script} not found.")
        sys.exit(1)

    check_pyinstaller()

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",                      # single executable
        "--console",                      # terminal application
        "--name", "pyforth",              # output name
        "--clean",                        # clean build cache
        "--noconfirm",                    # overwrite without asking
        forth_script,
    ]

    # macOS-specific: set the target arch for universal or native builds
    if platform.system() == "Darwin":
        arch = platform.machine()  # arm64 or x86_64
        print(f"Building for macOS ({arch})...")

        # Set a macOS bundle identifier (optional, helps with Gatekeeper)
        cmd.extend(["--osx-bundle-identifier", "com.pyforth.interpreter"])
    else:
        print(f"Building for {platform.system()}...")

    print(f"Running: {' '.join(cmd)}\n")
    result = subprocess.run(cmd, cwd=script_dir)

    if result.returncode == 0:
        exe_path = os.path.join(script_dir, "dist", "pyforth")
        print(f"\nBuild successful!")
        print(f"Executable: {exe_path}")
        print(f"\nTo run it:")
        print(f"  ./dist/pyforth")
        print(f"\nTo install system-wide (macOS):")
        print(f"  cp ./dist/pyforth /usr/local/bin/pyforth")
    else:
        print(f"\nBuild failed with exit code {result.returncode}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    build()
