#!/usr/bin/env python3
"""Chạy toàn bộ quy trình nạp dữ liệu Dashboard Watersilk 100% cục bộ trên máy tính.

Tính năng:
1. Tùy chọn đồng bộ các file Excel chưa xử lý từ thư mục Google Drive đồng bộ cục bộ
   (mặc định G:\\My Drive\\BC thang theo vung -> chuyển vào da-xu-ly sau khi nạp).
2. Chạy ingest_reports.py (tuần, CTT/NPP, CTBH, bán hàng, XNT nhiều tháng).
3. Chạy ingest.py (SX-TT tháng, doanh thu, sản lượng, giá đối thủ, lưu trữ file phụ).
4. Chuẩn hóa D.tt trong data/data.json theo đúng thực tế tiêu thụ D.sx[8].
5. Bảo đảm schema data/daily.json và data/market.json luôn sẵn sàng cho giao diện web.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
DASH_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ingest  # noqa: E402
import ingest_reports  # noqa: E402


import hashlib

def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_drive_folder(drive_dir: Path, inbox_dir: Path, data_dir: Path | None = None) -> list[str]:
    copied: list[str] = []
    if not drive_dir.exists():
        return copied
    done_dir = drive_dir / "da-xu-ly"
    done_dir.mkdir(exist_ok=True)
    inbox_dir.mkdir(parents=True, exist_ok=True)

    state_file = (data_dir or inbox_dir.parent / "data") / ".drive_sync_state.json"
    known_hashes: set[str] = set()
    if state_file.exists():
        try:
            known_hashes.update(json.loads(state_file.read_text(encoding="utf-8")).get("hashes", []))
        except Exception:
            pass
    # Bảo đảm không nạp trùng các file đang chờ trong inbox/ hoặc đã có trong processed/archive/failed
    for sub in (inbox_dir, inbox_dir / "processed", inbox_dir / "archive", inbox_dir / "failed"):
        if sub.exists():
            for existing in sub.glob("*.xls*"):
                if existing.is_file() and not existing.name.endswith(".meta.json"):
                    try:
                        known_hashes.add(_file_sha256(existing))
                    except OSError:
                        pass

    def _move_to_done(entry: Path, digest: str) -> None:
        """Chuyển file nguồn sang da-xu-ly, tránh để lại bản trùng nội dung."""
        dest_done = done_dir / entry.name
        if dest_done.exists():
            try:
                if _file_sha256(dest_done) == digest:
                    entry.unlink(missing_ok=True)
                    return
            except OSError:
                pass
            base_stem = f"{entry.stem}_{int(entry.stat().st_mtime)}"
            idx = 1
            while dest_done.exists():
                dest_done = done_dir / f"{base_stem}_{idx}{entry.suffix.lower()}"
                idx += 1
        shutil.move(str(entry), str(dest_done))

    def _stage_entry(entry: Path, move_to_done: bool) -> None:
        nonlocal known_hashes
        ext = entry.suffix.lower()
        if ext not in {".xls", ".xlsx", ".xlsm"} or entry.name.startswith("~$"):
            return
        try:
            digest = _file_sha256(entry)
        except OSError:
            return
        if digest in known_hashes:
            if move_to_done:
                _move_to_done(entry, digest)
            return
        target = inbox_dir / entry.name
        if target.exists():
            try:
                if target.is_file() and _file_sha256(target) == digest:
                    # Nội dung y hệt đã có sẵn trong inbox (có thể khác tên) -> không tạo thêm bản copy
                    known_hashes.add(digest)
                    if move_to_done:
                        _move_to_done(entry, digest)
                    return
            except OSError:
                pass
            base_stem = f"{entry.stem}_{int(entry.stat().st_mtime)}"
            idx = 1
            target = inbox_dir / f"{base_stem}{ext}"
            while target.exists():
                try:
                    if target.is_file() and _file_sha256(target) == digest:
                        known_hashes.add(digest)
                        if move_to_done:
                            _move_to_done(entry, digest)
                        return
                except OSError:
                    pass
                target = inbox_dir / f"{base_stem}_{idx}{ext}"
                idx += 1
        shutil.copy2(entry, target)
        Path(str(target) + ".meta.json").write_text(
            json.dumps(
                {
                    "source": "Google Drive (Cục bộ)",
                    "from": os.environ.get("USERNAME", "Chủ sở hữu"),
                    "original_path": str(entry),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        known_hashes.add(digest)
        if move_to_done:
            _move_to_done(entry, digest)
        copied.append(target.name)

    for entry in sorted(drive_dir.iterdir(), key=lambda p: p.stat().st_mtime):
        if entry.is_file():
            _stage_entry(entry, move_to_done=True)

    # Quét thêm da-xu-ly cho các file mới nhất (phòng trường hợp script Drive cũ vừa chuyển đi trước)
    if done_dir.exists():
        recent_done = sorted(
            (p for p in done_dir.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
        )[-12:]
        for entry in recent_done:
            _stage_entry(entry, move_to_done=False)

    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"hashes": sorted(known_hashes)}, ensure_ascii=False), encoding="utf-8")
    return copied


def reconcile_tt_from_sx(data_json_path: Path) -> int:
    if not data_json_path.exists():
        return 0
    d = json.loads(data_json_path.read_text(encoding="utf-8"))
    sx_rows = [r for r in d.get("sx", []) if len(r) >= 13 and r[2] in ("cl", "tp", "go") and not (len(r) > 13 and r[13])]
    by_ym: dict[tuple[int, int], list] = {}
    for row in d.get("tt", []):
        if len(row) >= 5:
            by_ym[(row[0], row[1])] = list(row)
    updated = 0
    for r in sx_rows:
        key = (r[0], r[1])
        cur = by_ym.setdefault(key, [r[0], r[1], None, None, None])
        idx = {"cl": 2, "tp": 3, "go": 4}[r[2]]
        val = r[8]
        if val is not None and cur[idx] != val:
            cur[idx] = val
            updated += 1
    if updated:
        d["tt"] = sorted(by_ym.values(), key=lambda x: (x[0], x[1]))
    d["dt"] = sorted(d.get("dt", []), key=lambda x: (x[0], x[1]))
    d["sx"] = sorted(d.get("sx", []), key=lambda x: (x[0], x[1], x[2]))
    d["comp"] = sorted(d.get("comp", []), key=lambda x: (x[0], x[1], x[2], x[3], x[4]))
    data_json_path.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return updated


def ensure_aux_json(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    daily_path = data_dir / "daily.json"
    if not daily_path.exists():
        daily_path.write_text(
            json.dumps({"summaries": [], "jumbo_daily": [], "updated_at": None}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    market_path = data_dir / "market.json"
    if not market_path.exists():
        market_path.write_text(
            json.dumps({"reports": [], "updated_at": None}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )


def run_local_ingest(
    dashboard_dir: Path = DASH_DIR,
    drive_dir: Path | None = None,
) -> dict:
    inbox_dir = dashboard_dir / "inbox"
    data_dir = dashboard_dir / "data"
    ensure_aux_json(data_dir)

    synced = sync_drive_folder(drive_dir, inbox_dir, data_dir=data_dir) if drive_dir else []

    old_argv = list(sys.argv)
    try:
        sys.argv = [str(SCRIPTS_DIR / "ingest_reports.py"), str(inbox_dir), str(data_dir)]
        ingest_reports.main()
        sys.argv = [str(SCRIPTS_DIR / "ingest.py"), str(inbox_dir), str(data_dir / "data.json")]
        ingest.main()
    finally:
        sys.argv = old_argv

    reconciled = reconcile_tt_from_sx(data_dir / "data.json")
    d = json.loads((data_dir / "data.json").read_text(encoding="utf-8"))
    w = json.loads((data_dir / "weekly.json").read_text(encoding="utf-8")) if (data_dir / "weekly.json").exists() else {"weeks": []}
    c = json.loads((data_dir / "ctt.json").read_text(encoding="utf-8")) if (data_dir / "ctt.json").exists() else {"snapshots": []}
    b = json.loads((data_dir / "ctbh.json").read_text(encoding="utf-8")) if (data_dir / "ctbh.json").exists() else {"versions": []}

    return {
        "ran_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "drive_synced": synced,
        "reconciled_tt": reconciled,
        "counts": {
            "dt": len(d.get("dt", [])),
            "sx": len(d.get("sx", [])),
            "sales": len(d.get("sales", [])),
            "comp": len(d.get("comp", [])),
            "xnt": len(d.get("xnt", [])),
            "weeks": len(w.get("weeks", [])),
            "ctt_snapshots": len(c.get("snapshots", [])),
            "ctbh_versions": len(b.get("versions", [])),
        },
        "latest_dt": max(d.get("dt", []), key=lambda x: (x[0], x[1])) if d.get("dt") else None,
        "latest_week": (w["weeks"][-1]["y"], w["weeks"][-1]["w"]) if w.get("weeks") else None,
        "latest_ctt": (c["snapshots"][-1]["y"], c["snapshots"][-1]["m"], c["snapshots"][-1].get("den_ngay")) if c.get("snapshots") else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Dashboard-Watersilk ingestion")
    parser.add_argument("--dashboard-dir", default=str(DASH_DIR))
    parser.add_argument("--drive-dir", default=r"G:\My Drive\BC thang theo vung")
    parser.add_argument("--no-drive", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    res = run_local_ingest(
        dashboard_dir=Path(args.dashboard_dir),
        drive_dir=None if args.no_drive else Path(args.drive_dir),
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("Local ingest summary:", json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
