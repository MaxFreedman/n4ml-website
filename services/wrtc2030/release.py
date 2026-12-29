"""Identify API code and bundled data, independent of the static site's commit."""
from hashlib import sha256
from pathlib import Path


def fingerprint():
    root = Path(__file__).parent
    digest = sha256()
    for path in sorted([*root.glob("*.py"), *root.glob("data/*")]):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


if __name__ == "__main__":
    print(fingerprint())
