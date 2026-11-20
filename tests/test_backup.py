# -*- coding: utf-8 -*-
"""Sao lưu và khôi phục (scripts/backup.py): sao lưu, xóa sạch dữ liệu, khôi phục, đăng nhập lại và mở được bài nộp
cũ; giữ N bản mới nhất; file nén có đường dẫn lạ bị từ chối; chạy được với Turso giả lập."""
import importlib.util
import io
import json
import os
import shutil
import tarfile
import time
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, auth, classroom, db, roadmap, testbank
from tests.test_auth import DataDirCase
from tests.test_db import TursoCase
from tests.test_roadmap import _package

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("backup", ROOT / "scripts" / "backup.py")
bk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bk)
PW = "12345678"


def _fill():
    """Tài khoản, lớp, bài nộp, lộ trình, gói đề, kho test: mỗi loại một ít."""
    ad = auth.register("ad@tdmu.edu.vn", PW, "Quản trị")
    gv = auth.register("gv@tdmu.edu.vn", PW)
    auth.register("a@student.tdmu.edu.vn", PW, "Nguyễn Văn An")
    k = classroom.create(gv, "KTLT K23")
    classroom.join("a@student.tdmu.edu.vn", k["code"])
    sid = auth.save_submission("a@student.tdmu.edu.vn", problem="Tổng hai số", code="int main() { /* tiếng Việt */ }",
                               package="p1", verdict="WA", summary={"error": "tran_so"})
    roadmap.save({"topics": [{"title": "Cơ bản", "problems": ["p1"], "skills": ["tran_so"]}]})
    _package(os.environ["DOANTN_PACKAGES"], "p1", "Tổng hai số")
    bank = testbank.Bank("b" * 32)
    bank.add_killer("1 2\n")
    bank.save()
    return ad, gv, k, sid


class Env(DataDirCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": os.path.join(self.data, "bank")})
        env.start()
        self.addCleanup(env.stop)
        self.out = Path(self.data) / "backups"

    def wipe(self):
        for name in ("doantn.db", "pkgs", "bank", "llm.json"):
            p = Path(self.data) / name
            shutil.rmtree(p, True) if p.is_dir() else p.unlink(missing_ok=True)
        db._READY.clear()

    def check_restored(self, k, sid):
        token, user = auth.login("a@student.tdmu.edu.vn", PW)  # băm mật khẩu (BLOB) còn nguyên
        self.assertEqual((user["name"], user["role"]), ("Nguyễn Văn An", "student"))
        self.assertEqual(auth.user_of(token)["email"], "a@student.tdmu.edu.vn")
        sub = auth.get_submission(sid)
        self.assertEqual((sub["code"], sub["summary"]["error"]), ("int main() { /* tiếng Việt */ }", "tran_so"))
        gv = auth.login("gv@tdmu.edu.vn", PW)[1]
        got = classroom.managed(gv)[0]
        self.assertEqual((got["name"], got["code"], got["members"]), ("KTLT K23", k["code"], 1))
        self.assertEqual(roadmap.load()[0]["topics"][0]["title"], "Cơ bản")


class BackupTests(Env):
    def test_backup_wipe_restore(self):
        _ad, _gv, k, sid = _fill()
        (Path(self.data) / "llm.json").write_text('{"enabled": ["deepseek"]}', encoding="utf-8")
        path = bk.backup(self.out)
        self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")
        m = bk.read_manifest(path)
        self.assertEqual((m["backend"], m["tables"]["users"], m["tables"]["submissions"], m["dirs"]["testbank"]),
                         ("sqlite", 3, 1, 1))
        self.assertGreater(m["dirs"]["packages"], 0)
        with tarfile.open(path) as tar:
            names = tar.getnames()
        self.assertIn("data/llm.json", names)
        self.assertFalse([n for n in names if n.endswith((".lock", ".env"))])
        self.wipe()
        self.assertEqual(auth.list_users(), [])
        self.assertEqual(api_run.list_packages(), [])
        done = bk.restore(path)["restored"]
        self.assertEqual((done["users"], done["class_members"]), (3, 1))
        self.check_restored(k, sid)
        self.assertEqual([p["id"] for p in api_run.list_packages()], ["p1"])
        self.assertEqual(testbank.Bank("b" * 32).killers(), ["1 2\n"])
        self.assertTrue((Path(self.data) / "llm.json").is_file())

    def test_dump_is_one_snapshot_while_the_server_writes(self):
        """Giữa lúc đọc hai bảng, máy chủ ghi thêm tài khoản và bài nộp: bản sao lưu không được có bài nộp của tài
        khoản mà nó không có."""
        _fill()
        real = bk._tables

        def tables_then_write(con):
            names = real(con)
            auth.register("xen@student.tdmu.edu.vn", PW)  # máy chủ ghi trong lúc bản sao lưu đang đọc
            auth.save_submission("xen@student.tdmu.edu.vn", problem="P", code="x", verdict="AC")
            return names

        with mock.patch.object(bk, "_tables", side_effect=tables_then_write):
            got = bk.dump_db()
        users = {u["email"] for u in got["users"]}
        self.assertTrue({s["email"] for s in got["submissions"]} <= users)
        self.assertEqual(len(auth.list_users()), 4)  # việc ghi của máy chủ không bị chặn

    def test_restore_replaces_newer_data(self):
        _ad, _gv, k, sid = _fill()
        path = bk.backup(self.out)
        auth.register("moi@student.tdmu.edu.vn", PW)  # sau bản sao lưu
        _package(os.environ["DOANTN_PACKAGES"], "p2", "Bài thêm sau")
        bk.restore(path)
        self.assertEqual(len(auth.list_users()), 3)
        self.assertEqual([p["id"] for p in api_run.list_packages()], ["p1"])
        self.check_restored(k, sid)

    def test_keeps_the_newest_n(self):
        _fill()
        self.out.mkdir()
        for day in range(1, 6):
            (self.out / f"doantn-2026010{day}-020000.tar.gz").write_bytes(b"x")
        (self.out / "ghi-chu.txt").write_text("không phải bản sao lưu", encoding="utf-8")
        new = bk.backup(self.out, keep=3)
        left = sorted(p.name for p in self.out.glob("doantn-*.tar.gz"))
        self.assertEqual(left, ["doantn-20260104-020000.tar.gz", "doantn-20260105-020000.tar.gz", new.name])
        self.assertTrue((self.out / "ghi-chu.txt").exists())
        self.assertFalse(list(self.out.glob("*.part")))

    def test_archive_with_escaping_paths_is_rejected(self):
        _fill()
        bad = Path(self.data) / "bad.tar.gz"
        victim = Path(self.data) / "victim.txt"
        for name, kind in (("../victim.txt", "file"), ("/etc/doantn-test", "file"), ("link", "symlink")):
            with tarfile.open(bad, "w:gz") as tar:
                info = tarfile.TarInfo(name)
                if kind == "symlink":
                    info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                    tar.addfile(info)
                else:
                    info.size = 1
                    tar.addfile(info, io.BytesIO(b"x"))
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "không hợp lệ"):
                bk.restore(bad)
        self.assertFalse(victim.exists())
        self.assertEqual(len(auth.list_users()), 3)  # bản lỗi không đụng tới dữ liệu đang có

    def test_unknown_tables_and_columns_are_ignored(self):
        _fill()
        tables = bk.dump_db()
        tables["bang_la"] = [{"a": 1}]
        tables["users"][0]["cot_la"] = "x"
        done = bk.load_db(tables)
        self.assertNotIn("bang_la", done)
        self.assertEqual(done["users"], 3)
        auth.login("ad@tdmu.edu.vn", PW)

    def test_cli(self):
        import contextlib

        _ad, _gv, k, sid = _fill()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(bk.main(["--out", str(self.out)]), 0)
        archive = next(self.out.glob("doantn-*.tar.gz"))
        self.assertIn(str(archive), buf.getvalue())
        self.wipe()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(bk.main(["restore", str(archive)]), 0)  # không có --yes: chỉ xem
        self.assertIn("Chưa ghi gì", buf.getvalue())
        self.assertEqual(auth.list_users(), [])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(bk.main(["restore", str(self.out / "khong-co.tar.gz")]), 2)
            self.assertEqual(bk.main(["restore", str(archive), "--yes"]), 0)
        self.check_restored(k, sid)


class BackupOnTursoTests(TursoCase):
    def test_turso_round_trip_and_sqlite_to_turso(self):
        with mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": os.path.join(self.data, "bank")}):
            _ad, _gv, k, sid = _fill()
            path = bk.backup(Path(self.data) / "backups")
            self.assertEqual(bk.read_manifest(path)["backend"], "turso")
            with auth._db() as con:
                for t in ("users", "submissions", "classes", "class_members", "settings", "sessions"):
                    con.execute(f"DELETE FROM {t}")
            self.assertEqual(auth.list_users(), [])
            bk.restore(path)
            Env.check_restored(self, k, sid)
            self.assertFalse((auth.data_dir() / "doantn.db").exists())
            # cùng bản sao lưu khôi phục vào SQLite: chuyển Turso → SQLite
            with mock.patch.dict(os.environ, {"TURSO_DATABASE_URL": ""}):
                db._READY.clear()
                bk.restore(path)
                Env.check_restored(self, k, sid)
                self.assertTrue((auth.data_dir() / "doantn.db").exists())


if __name__ == "__main__":
    unittest.main()
