"""Copy only required ATTT artifacts from its ZIP; never rewrite original files.

Run from anywhere: python c3-service/prepare_vendor.py --archive <full ZIP>
Existing files must match the ZIP exactly; differing copies are never overwritten.
"""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
PREFIX = "C3Phish_experiment_v2/"


def selected(name, include_validation):
    if "__pycache__" in name or name.endswith(".pyc"):
        return False
    return (name in {"example_predict.py", "requirements.txt", "Dockerfile", "RESULTS_v2.md"}
            or name.startswith(("c3phish/", "webapp/", "models/distilbert-base-uncased/", "models/ft_distilbert_seed0/"))
            or name in {"models/seed0_models.joblib", "models/seed0_c3ft.joblib"}
            or name.startswith("results/") and (name.endswith((".md", ".csv", ".png")) or name.endswith("_test_predictions.parquet") or name == "results/deployment_check.json")
            or include_validation and name == "data/processed/emails.parquet")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--include-validation", action="store_true", help="Also copy processed email corpus for a separate integrity check")
    args = parser.parse_args()
    vendor = (ROOT / "vendor").resolve()
    manifest = []
    with zipfile.ZipFile(args.archive) as archive:
        entries = [i for i in archive.infolist() if not i.is_dir() and i.filename.startswith(PREFIX) and selected(i.filename[len(PREFIX):], args.include_validation)]
        needed = sum(i.file_size for i in entries)
        if shutil.disk_usage(ROOT).free < needed + 1024**3:
            raise SystemExit("Not enough free space for the selected runtime artifacts.")
        print(f"Preparing {len(entries)} unchanged files ({needed / 1024**2:.1f} MiB).", flush=True)
        for entry in entries:
            relative = PurePosixPath(entry.filename[len(PREFIX):])
            target = (vendor / Path(*relative.parts)).resolve()
            if relative.is_absolute() or ".." in relative.parts or not target.is_relative_to(vendor):
                raise SystemExit("Unsafe archive path")
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".extracting")
            try:
                with archive.open(entry) as src, temp.open("xb") as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
                sha = digest(temp)
                if target.exists():
                    if digest(target) != sha:
                        raise SystemExit(f"Existing file differs; refusing to replace: {relative}")
                    temp.unlink()
                else:
                    temp.replace(target)
                manifest.append({"path": str(relative), "bytes": entry.file_size, "sha256": sha, "zip_crc32": f"{entry.CRC:08x}"})
            finally:
                if temp.exists():
                    temp.unlink()
        # config.py creates these on import. Prepare them so serving can mount
        # the entire vendor directory read-only and disable bytecode writes.
        for directory in ("data/processed", "data/cache", "results/figures", "results/tables", "models"):
            (vendor / directory).mkdir(parents=True, exist_ok=True)
    source_stat = args.archive.stat()
    out = {"source_archive": args.archive.name, "source_bytes": source_stat.st_size,
           "policy": "Files copied verbatim; ATTT archive, source, weights and stored results unchanged", "files": manifest}
    (ROOT / "vendor-manifest.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Ready: {vendor}. Manifest records SHA-256 for every copied file.")


if __name__ == "__main__":
    main()
