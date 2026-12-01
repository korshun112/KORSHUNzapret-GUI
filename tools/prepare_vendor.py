"""Obtain the exact runtime from the owner's pinned v1.2.0 release."""
import argparse
import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/korshun112/KORSHUNzapret-GUI/releases/download/v1.2.0/KORSHUNZapret.zip"
SHA256 = "20941dc9b0842c4381878c52beaf8ee612eef26b82bc3cefc2a203c08428aed7"
ROOT = Path(__file__).resolve().parents[1]


def prepare(archive):
    with archive.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != SHA256:
        raise ValueError(f"SHA-256 архива не совпал: {actual}")
    count = 0
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            path = item.filename.replace("\\", "/")
            marker = "_internal/"
            if marker not in path:
                continue
            relative = path.split(marker, 1)[1]
            if not (relative.startswith("zapret/") or relative == "TgWsProxy_windows.exe"):
                continue
            destination = (ROOT / "vendor" / relative).resolve()
            if not destination.is_relative_to((ROOT / "vendor").resolve()):
                raise ValueError("Небезопасный путь в ZIP")
            if item.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as src, destination.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                count += 1
    if not (ROOT / "vendor/zapret/bin/winws.exe").is_file() or not (ROOT / "vendor/TgWsProxy_windows.exe").is_file():
        raise ValueError("В архиве отсутствуют обязательные компоненты")
    print(f"Проверен SHA-256; распаковано файлов: {count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, default=ROOT / "vendor-release-1.2.0.zip")
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        urllib.request.urlretrieve(URL, args.archive)
    prepare(args.archive)
