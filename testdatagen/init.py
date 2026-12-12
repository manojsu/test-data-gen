"""
init: copy the default configuration into the current directory, so a project can edit and version its own.

    testdatagen init

Files in ./config, ./reference and ./directory take precedence over the defaults shipped with the package.
"""
import argparse, os, shutil
from .core import shipped

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen init", description="Copy the default config into this directory.")
    ap.add_argument("--dir", default=".", help="where to write (default: here)")
    ap.add_argument("--force", action="store_true", help="overwrite files that already exist")
    args = ap.parse_args(argv)
    src = shipped("config"); made = []; kept = []
    for folder, _, files in os.walk(src):
        rel = os.path.relpath(folder, src)
        for name in sorted(files):
            if not name.endswith((".yaml", ".json")): continue
            dst = os.path.normpath(os.path.join(args.dir, "config", rel, name))
            if os.path.abspath(dst) == os.path.abspath(os.path.join(folder, name)): kept.append(dst); continue
            if os.path.exists(dst) and not args.force: kept.append(dst); continue
            os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(os.path.join(folder, name), dst); made.append(dst)
    os.makedirs(os.path.join(args.dir, "directory"), exist_ok=True)
    for p in made: print("  wrote", p)
    for p in kept: print("  kept ", p)
    print(f"{len(made)} files written, {len(kept)} left as they were. Edit config/policy.yaml, config/corridors.yaml and config/origins.yaml to match "
          "your platform; put a bank directory extract in directory/banks.csv if you have one.")
    return 0
