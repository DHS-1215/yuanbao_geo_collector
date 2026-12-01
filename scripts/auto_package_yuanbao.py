"""Create and verify a per-batch Yuanbao GEO ZIP after a complete batch."""

import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path

from app.yuanbao.packager import PACKAGE_FILES, create_package


def _read_jsonl(data):
    return [json.loads(line) for line in data.decode("utf-8-sig").splitlines() if line.strip()]


def _verify_zip(path, batch_id, product_id, task_count):
    with zipfile.ZipFile(path, "r") as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP CRC check failed")
        filenames = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
        if len(filenames) != len(set(filenames)):
            raise RuntimeError("Duplicate ZIP entry names")
        names = set(filenames)
        if not set(PACKAGE_FILES).issubset(names):
            raise RuntimeError("Missing GEO protocol files")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest.get("batch_id") != batch_id:
            raise RuntimeError("ZIP batch ID mismatch")
        if manifest.get("product_id") != product_id:
            raise RuntimeError("ZIP product ID mismatch")
        if manifest.get("task_count") != task_count:
            raise RuntimeError("ZIP task count mismatch")

        tasks = _read_jsonl(archive.read("tasks.jsonl"))
        answers = _read_jsonl(archive.read("answers.jsonl"))
        if len(tasks) != task_count or len(answers) != task_count:
            raise RuntimeError("Incomplete task/answer rows")

        screenshots = {name for name in names
                       if name.startswith("screenshots/") and name.endswith(".png")}
        refs = [a.get("screenshot_path") for a in answers]
        if (len(screenshots) != task_count or
                len(refs) != task_count or
                any(not ref for ref in refs) or
                len(set(refs)) != task_count or
                set(refs) != screenshots):
            raise RuntimeError("Screenshot count/reference mismatch")

        hashes = json.loads(archive.read("checksums.json")).get("files")
        if not isinstance(hashes, dict) or names - {"checksums.json"} != set(hashes):
            raise RuntimeError("Checksum file list mismatch")
        for name, expected in hashes.items():
            actual = hashlib.sha256(archive.read(name)).hexdigest()
            if actual.lower() != str(expected).lower():
                raise RuntimeError("SHA256 mismatch: " + name)

    return {"tasks": len(tasks), "answers": len(answers),
            "screenshots": len(screenshots), "checksums": len(hashes)}


def package_finished_batch(*, batch_id, product_id, task_count,
                           source_dir="output/test_batch"):
    if not batch_id.startswith("batch_" + product_id + "_"):
        raise RuntimeError("Invalid batch/product combination")
    if not isinstance(task_count, int) or task_count <= 0:
        raise RuntimeError("Invalid task count")

    source = Path(source_dir)
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
    if (manifest.get("batch_id") != batch_id or
            manifest.get("product_id") != product_id or
            manifest.get("task_count") != task_count):
        raise RuntimeError("Source export batch/product/count mismatch")

    archive_dir = Path("output/packages")
    archive = archive_dir / ("yuanbao_" + batch_id[len("batch_"):] + ".zip")

    if archive.exists():
        stats = _verify_zip(archive, batch_id, product_id, task_count)
        print("[AUTO PACKAGE] Existing verified package:", archive.resolve())
        print("[AUTO PACKAGE]", stats)
        return archive

    archive_dir.mkdir(parents=True, exist_ok=True)
    staging = archive_dir / ("." + archive.name + ".partial.zip")
    if staging.exists():
        raise RuntimeError("Partial archive exists; inspect it first: " + str(staging))

    try:
        create_package(source_dir=str(source), zip_path=str(staging))
        stats = _verify_zip(staging, batch_id, product_id, task_count)
        if archive.exists():
            raise RuntimeError("Archive appeared during packaging: " + str(archive))
        # Atomic no-clobber publish on the same Windows/NTFS volume.
        os.link(staging, archive)
        _verify_zip(archive, batch_id, product_id, task_count)
    except Exception:
        # Preserve staging on failure for diagnostics; never overwrite archive.
        raise
    else:
        staging.unlink()

    print("[AUTO PACKAGE]", archive.resolve())
    print("[AUTO PACKAGE]", stats)
    print("[AUTO PACKAGE] ZIP CRC/SHA256 PASS")
    return archive


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--product-id", required=True)
    parser.add_argument("--expected-count", required=True, type=int)
    args = parser.parse_args()
    package_finished_batch(batch_id=args.batch_id,
                           product_id=args.product_id,
                           task_count=args.expected_count)


if __name__ == "__main__":
    main()