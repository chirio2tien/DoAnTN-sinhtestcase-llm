# -*- coding: utf-8 -*-
"""Kho test theo đề cho server web: dùng lại thứ đã tốn công tạo ở các lượt nộp trước của cùng đề.

Khóa = sha256(đề đã chuẩn hóa + ví dụ + ràng buộc đã chuẩn hóa + cách so output), không phụ thuộc code nộp. Đề được bỏ
khác biệt khoảng trắng, hoa thường và ký hiệu LaTeX ($ và dấu gạch ngược): dán lại cùng bài vẫn trúng kho. Câu chữ của đề vẫn nằm trong
khóa vì hai đề có thể trùng cả ví dụ lẫn ràng buộc mà cách tính khác nhau (4A "w tách được thành hai số chẵn" và "w chia
hết cho 4" cùng w ≤ 100, cùng ví dụ 8 → YES): dùng chung đáp án thì chấm sai. Mỗi đề một file JSON:
  killers  input từng làm một bài nộp sai (WA/RE/TLE… đã xác nhận), mới nhất trước — chạy ngay sau ví dụ
           (cùng fail_fast: lỗi hay gặp bị bắt ở vài test đầu); chỉ lưu input ≤ 64 KB;
  killer_keys  sha1 của MỌI input từng bắt lỗi (cả test lớn): test lớn do bộ sinh có seed tạo lại y hệt, chỉ cần
           biết để đưa lên đầu, không cần lưu nguyên văn;
  answers  {oracle_id: {sha1(input): output}} — output của oracle đã kiểm chứng; oracle_id = sha256(code oracle),
           oracle đổi thì không dùng đáp án cũ;
  gen      {sha1(chương trình): stdout} — output bộ sinh do LLM viết (loại gen), không chạy lại trong sandbox;
  rejected sha1 của input mà giảng viên xác nhận là chấm sai (báo cáo của sinh viên, src/reports.py): không lưu làm
           test bắt lỗi, không dùng đáp án đã nhớ, và pipeline bỏ input đó khỏi bộ test (trừ ví dụ của đề).
  oracle   mã nguồn các lời giải LLM đã qua ví dụ (+ checker) của lượt chấm đầu: lượt sau biên dịch lại thay vì gọi LLM
           (mỗi lần dựng 4–15 nghìn token, 60–80 giây). Giảng viên loại một input (reject) thì xóa, lượt sau dựng lại.

File <khóa>.suite.json: bộ test sinh từ ràng buộc (sau khi rút gọn) + test theo hằng số trong code, để lượt nộp lại
không sinh lại (p008: 1,2–1,9 giây mỗi lượt). Gắn nhãn phiên bản bộ sinh: đổi mã bộ sinh thì sinh lại.

Nhiều worker cùng ghi: khóa fcntl trên file .lock, đọc lại rồi gộp trước khi ghi (ghi file tạm + os.replace).
Thư mục: DOANTN_TESTBANK_DIR (mặc định <repo>/.cache/testbank).
"""

from __future__ import annotations

import hashlib
import json
import os
import unicodedata
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_KILLERS = 20
MAX_INPUT_BYTES = 64 * 1024  # test lớn hơn không lưu (tốn đĩa, chạy lại đắt)
MAX_ANSWERS = 5000
MAX_GEN = 300
MAX_REJECTED = 500
MAX_SUITE_BYTES = 16 * 1024 * 1024  # bộ test lớn hơn không lưu, lượt sau sinh lại như cũ


def bank_dir() -> Path:
    return Path(os.environ.get("DOANTN_TESTBANK_DIR") or ROOT / ".cache" / "testbank")


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _canon_constraints(text: str) -> str:
    """Ràng buộc YAML → chuỗi chuẩn (khóa sắp xếp): khác khoảng trắng, thứ tự khóa hay chú thích vẫn ra cùng khóa."""
    import yaml
    try:
        data = yaml.safe_load(text or "")
    except yaml.YAMLError:
        data = None
    return json.dumps(data, ensure_ascii=False, sort_keys=True, default=str) if data is not None else (text or "").strip()


def _canon_statement(text: str) -> str:
    """Đề → chuỗi chuẩn: bỏ $ và \\ của LaTeX, khác biệt khoảng trắng / xuống dòng / hoa thường."""
    text = unicodedata.normalize("NFC", text or "").replace("$", "").replace("\\", "")
    return " ".join(text.lower().split())


def problem_key(statement: str, samples: list, constraints_yaml: str, checker: dict | None = None) -> str:
    """Khóa kho test của một đề (xem đầu module). checker: cách so output (src/oracle/checkers.py), đổi thì đáp án đã
    nhớ có thể không còn đúng."""
    pairs = [(getattr(s, "input_text", None) or (s.get("input") if isinstance(s, dict) else "") or "",
              getattr(s, "output_text", None) or (s.get("output") if isinstance(s, dict) else "") or "")
             for s in samples or []]
    raw = json.dumps([_canon_statement(statement), [(a.strip(), b.strip()) for a, b in pairs],
                      _canon_constraints(constraints_yaml)] + ([checker] if checker else []),
                     ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def oracle_id(code: str | None, runtime: str | None) -> str | None:
    return hashlib.sha256(f"{runtime}\n{code}".encode("utf-8")).hexdigest()[:16] if code else None


class Bank:
    def __init__(self, key: str, folder: Path | None = None) -> None:
        self.key = key
        self.folder = Path(folder or bank_dir())
        self.path = self.folder / f"{key}.json"
        self.data = self._read()
        self.new_killers: list[str] = []
        self.new_answers: dict[str, dict[str, str]] = {}
        self.new_gen: dict[str, str] = {}
        self.stats = {"killers_loaded": 0, "answers_reused": 0, "gen_reused": 0}

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return {"killers": list(data.get("killers") or []), "killer_keys": list(data.get("killer_keys") or []),
                "answers": dict(data.get("answers") or {}), "gen": dict(data.get("gen") or {}),
                "rejected": list(data.get("rejected") or []), "oracle": data.get("oracle") or None,
                "ready": dict(data.get("ready") or {})}

    def is_rejected(self, text: str) -> bool:
        return _sha(text.strip()) in self.data["rejected"]

    def without_rejected(self, tests: list[str]) -> list[str]:
        """Bỏ input giảng viên đã xác nhận là chấm sai (đáp án của hệ thống cho input đó không tin được)."""
        bad = set(self.data["rejected"])
        return [t for t in tests if _sha(t.strip()) not in bad] if bad else tests

    def reject(self, text: str) -> None:
        """Giảng viên xác nhận hệ thống chấm sai trên input này: gỡ khỏi test bắt lỗi, xóa đáp án đã nhớ, ghi vào
        rejected. Ghi ngay (không chờ save)."""
        key, raw = _sha(text.strip()), _sha(text)
        with self._locked():
            data = self._read()
            data["killers"] = [k for k in data["killers"] if _sha(k.strip()) != key]
            data["killer_keys"] = [k for k in data["killer_keys"] if k != key]
            for items in data["answers"].values():
                items.pop(raw, None)
                items.pop(key, None)
            data["rejected"] = list(dict.fromkeys([key] + data["rejected"]))[:MAX_REJECTED]
            data["oracle"] = None  # lời giải đã lưu cho đáp án sai: không tin nữa
            self._write(data)
        self.data = data

    def oracle(self) -> dict | None:
        return self.data["oracle"]

    def put_oracle(self, entry: dict | None) -> None:
        """Lưu (hoặc xóa khi None) lời giải tham chiếu của đề. Ghi ngay: lượt nộp song song của cùng đề dùng được."""
        with self._locked():
            data = self._read()
            data["oracle"] = entry
            self._write(data)
        self.data = data

    def _write(self, data: dict) -> None:
        tmp = self.path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def killers(self) -> list[str]:
        out = self.without_rejected(list(self.data["killers"]))
        self.stats["killers_loaded"] = len(out)
        return out

    def is_killer(self, text: str) -> bool:
        return _sha(text.strip()) in self._keys

    @property
    def _keys(self) -> set[str]:
        return set(self.data["killer_keys"]) | {_sha(k.strip()) for k in self.data["killers"]}

    def first_killers(self, tests: list[str]) -> list[str]:
        """Đưa các test từng bắt lỗi lên đầu, giữ thứ tự còn lại."""
        keys = self._keys
        hit = [t for t in tests if _sha(t.strip()) in keys]
        return hit + [t for t in tests if _sha(t.strip()) not in keys]

    def add_killer(self, text: str) -> None:
        if text not in self.new_killers and not self.is_rejected(text):
            self.new_killers.append(text)

    def answer(self, oid: str | None, text: str) -> str | None:
        if not oid:
            return None
        got = None if self.is_rejected(text) else (self.data["answers"].get(oid) or {}).get(_sha(text))
        if got is not None:
            self.stats["answers_reused"] += 1
        return got

    def answers(self, oid: str | None, texts: list[str]) -> dict[str, str]:
        """Đáp án đã nhớ của các input (không tính vào số đáp án dùng lại: lượt chấm còn hỏi lại từng test)."""
        reused = self.stats["answers_reused"]
        found = {t: got for t in texts if (got := self.answer(oid, t)) is not None}
        self.stats["answers_reused"] = reused
        return found

    def put_answer(self, oid: str | None, text: str, output: str) -> None:
        if oid and output is not None and len(text.encode("utf-8")) <= MAX_INPUT_BYTES and not self.is_rejected(text):
            self.new_answers.setdefault(oid, {})[_sha(text)] = output

    def gen_output(self, code: str) -> str | None:
        got = self.data["gen"].get(_sha(code))
        if got is not None:
            self.stats["gen_reused"] += 1
        return got

    def put_gen(self, code: str, stdout: str) -> None:
        if len(stdout.encode("utf-8")) <= MAX_INPUT_BYTES:
            self.new_gen[_sha(code)] = stdout

    def is_ready(self, mode: str, tag: str) -> bool:
        """Đề đã chuẩn bị xong cho cách lấy đáp án `mode` ("auto" = lời giải LLM đã lưu, "ref:<hash>" = lời giải tham
        chiếu): bộ test nhãn `tag` đã lưu, đáp án đã tính. Lời giải LLM bị bỏ (reject) thì phải chuẩn bị lại."""
        return bool(tag) and self.data["ready"].get(mode) == tag and (mode != "auto" or bool(self.data["oracle"]))

    def mark_ready(self, mode: str, tag: str) -> None:
        with self._locked():
            data = self._read()
            data["ready"][mode] = tag
            self._write(data)
        self.data["ready"] = data["ready"]

    def suite(self, tag: str) -> dict | None:
        """Bộ test đã sinh của đề (put_suite), chỉ khi cùng nhãn phiên bản bộ sinh."""
        try:
            data = json.loads((self.folder / f"{self.key}.suite.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("tag") == tag and data.get("partition") else None

    def put_suite(self, entry: dict) -> None:
        text = json.dumps(entry, ensure_ascii=False)
        if len(text.encode("utf-8")) > MAX_SUITE_BYTES:
            return
        path = self.folder / f"{self.key}.suite.json"
        with self._locked():
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)

    @contextmanager
    def _locked(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / f"{self.key}.lock", "w") as lock:
            try:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX)
            except ImportError:  # Windows: không khóa (dev một tiến trình)
                pass
            yield

    def save(self) -> None:
        if not (self.new_killers or self.new_answers or self.new_gen):
            return
        with self._locked():
            data = self._read()  # worker khác có thể vừa ghi: gộp, không ghi đè
            bad = set(data["rejected"])  # giảng viên vừa loại trong lúc lượt này đang chấm: không ghi lại
            self.new_killers = [k for k in self.new_killers if _sha(k.strip()) not in bad]
            small = [k for k in self.new_killers if len(k.encode("utf-8")) <= MAX_INPUT_BYTES]
            killers = small[::-1] + [k for k in data["killers"] if k not in small]
            data["killers"] = killers[:MAX_KILLERS]
            keys = [_sha(k.strip()) for k in self.new_killers[::-1]]
            data["killer_keys"] = list(dict.fromkeys(keys + data["killer_keys"]))[:5 * MAX_KILLERS]
            for oid, items in self.new_answers.items():
                merged = {**data["answers"].get(oid, {}), **items}
                data["answers"][oid] = dict(list(merged.items())[-MAX_ANSWERS:])
            data["gen"] = dict(list({**data["gen"], **self.new_gen}.items())[-MAX_GEN:])
            self._write(data)
        self.data = data
        self.new_killers, self.new_answers, self.new_gen = [], {}, {}
