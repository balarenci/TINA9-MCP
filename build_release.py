"""Build and check the self-contained Windows x64 stdio distribution."""
import hashlib
import importlib.metadata as metadata
import os
from pathlib import Path
import platform
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
DATA = ["categories.csv", "field_profiles.csv", "params.csv", "pickers.csv", "TINA9_Icon_Map.csv"]
DOCS = ["README.md", "codex.example.toml", "mcp.example.json", "Check.cmd", "CheckLive.cmd", "TOOLS.md",
        "Desktop.cmd", "desktop.example.toml"]


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT, timeout=420)


def main():
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--exe-only", action="store_true")
    mode.add_argument("--package-tested", metavar="SHA256", help="Reuse the exact previously tested binary")
    opts = cli.parse_args()
    if sys.platform != "win32" or platform.machine().upper() not in {"AMD64", "X86_64"} or sys.maxsize < 2**32:
        raise SystemExit("Build with a 64-bit Python on Windows x64.")
    from server import VERSION
    exe = ROOT / "dist" / f"v{VERSION}" / "TINA9-MCP.exe"
    archive = ROOT / "dist" / f"TINA9_MCP_v{VERSION}_win64.zip"
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console",
            "--distpath", str(exe.parent), "--name", "TINA9-MCP", "--noupx", "--log-level", "WARN"]
    for name in DATA:
        args.extend(["--add-data", name + os.pathsep + "."])
    if opts.package_tested:
        if hashlib.sha256(exe.read_bytes()).hexdigest() != opts.package_tested.lower():
            raise SystemExit("The binary differs from the acceptance run.")
        if subprocess.check_output([str(exe), "--version"], text=True, timeout=25).strip() != VERSION:
            raise SystemExit("Version mismatch")
    else:
        run(*args, "server.py")
    run(str(exe), "--self-test")
    run(str(exe), "--allow-control", "--self-test")
    run(sys.executable, "-B", "smoke.py", str(exe))
    if opts.exe_only:
        return
    license_path = next(f.locate() for f in metadata.files("pyinstaller") if f.name == "COPYING.txt")
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=8) as out:
        out.write(exe, exe.name)
        for name in DOCS:
            out.write(ROOT / name, name)
        out.write(Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python.txt")
        out.write(license_path, "licenses/PyInstaller.txt")
    with ZipFile(archive) as out:
        if out.testzip() or out.read(exe.name) != exe.read_bytes():
            raise RuntimeError("Archive check failed")
        if opts.package_tested and hashlib.sha256(out.read(exe.name)).hexdigest() != opts.package_tested.lower():
            raise RuntimeError("Archive does not contain the tested executable")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive.name, digest)


if __name__ == "__main__":
    main()
