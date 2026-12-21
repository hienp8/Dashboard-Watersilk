"""Chống nạp trùng file báo cáo Excel trong inbox theo SHA-256 nội dung.

Cùng một file nhận từ nhiều nguồn (Email, Zalo, Google Drive cục bộ) có thể bị lưu
thành các tên khác nhau trong inbox. Module này nhận diện nội dung đã xử lý để
không ghi trùng dữ liệu/lịch sử cập nhật.
"""
from __future__ import annotations

import hashlib
from pathlib import Path


def file_sha256(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def known_processed_hashes(inbox: Path | str) -> set[str]:
    """Tập SHA-256 của các file Excel đã xử lý/lưu trữ thành công trong inbox.

    Không gồm inbox/failed để workflow retry_failed có thể đưa file lỗi trở lại xử lý.
    """
    inbox = Path(inbox)
    hashes: set[str] = set()
    for sub in ("processed", "archive"):
        d = inbox / sub
        if not d.exists():
            continue
        for p in d.glob("*.xls*"):
            if p.is_file() and not p.name.endswith(".meta.json"):
                try:
                    hashes.add(file_sha256(p))
                except OSError:
                    pass
    return hashes


def drop_duplicate(path: Path | str) -> None:
    """Xóa file trùng trong inbox cùng file meta đi kèm."""
    p = Path(path)
    meta = Path(str(p) + ".meta.json")
    for f in (p, meta):
        try:
            if f.exists():
                f.unlink()
        except OSError:
            pass
