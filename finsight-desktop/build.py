"""
PyInstaller Build Script for FinSight Desktop App (.exe)
"""
import os
import sys
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def build_executable():
    print("Building FinSight Standalone Desktop Executable with PyInstaller...")

    entry_point = BASE_DIR / "main.py"
    dist_dir = BASE_DIR / "dist"
    build_dir = BASE_DIR / "build"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",  # or --onefile
        "--windowed", # Hide console window
        "--name=FinSight",
        f"--distpath={dist_dir}",
        f"--workpath={build_dir}",
        "--clean",
        str(entry_point)
    ]

    print(f"Executing command: {' '.join(cmd)}")
    subprocess.check_call(cmd, cwd=BASE_DIR)
    print("Build completed successfully! Executable generated in 'dist/FinSight/FinSight.exe'.")

if __name__ == "__main__":
    build_executable()
