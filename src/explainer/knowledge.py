# -*- coding: utf-8 -*-
"""Kho ghi chú cho hỏi đáp (RAG): truy xuất vài ghi chú kiến thức hợp với lượt chấm và câu hỏi, đưa vào prompt.

Mỗi ghi chú là kiến thức chung về một kiểu lỗi (tràn số, chỉ số mảng, TLE…), không gắn với bài nào, nên không chứa
lời giải. Giảng viên sửa kho ở trang Quản lý; bản sửa lưu JSON trong bảng settings (khóa "knowledge", SQLite hoặc
Turso, src/auth.py), chưa ai sửa thì dùng DEFAULT dưới đây.

Truy xuất (retrieve) không dùng embedding: kho chỉ vài chục ghi chú, đủ để chấm điểm BM25 trên từ đã bỏ dấu, cộng
thêm điểm khi ghi chú thuộc đúng nhóm lỗi của lượt chấm (src/roadmap.error_group). Truy vấn gồm câu hỏi, loại lỗi
sanitizer báo và verdict. Ghi chú dưới ngưỡng MIN_SCORE bị bỏ, nên câu hỏi không dính tới ghi chú nào thì prompt
giữ như cũ.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata

from src import roadmap

KEY = "knowledge"
MAX_NOTES = 60
TOP_K = 2
GROUP_BOOST = 3.0  # điểm cộng khi ghi chú thuộc nhóm lỗi của lượt chấm
MIN_SCORE = 3.0  # dưới ngưỡng này coi như không liên quan: đúng nhóm lỗi là đủ, khác nhóm thì từ khóa phải trúng nhiều
RELATIVE = 0.5  # ghi chú thứ hai phải đạt ít nhất từng ấy phần điểm của ghi chú đầu
_BM25_K1, _BM25_B = 1.2, 0.75
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
_LANGS = ("", "cpp", "python")
_TOKEN = re.compile(r"[a-z0-9]+")
# từ quá chung trong câu hỏi tiếng Việt (đã bỏ dấu) và tiếng Anh: không mang nghĩa để chọn ghi chú
_STOP = set("""
a ai anh ban bi bai cac can cho chua co cua da dang dc de den di do dong duoc em gi giai giup ham hay hoi hom khi
khong ko la lai lam main minh mot nao nay neu nen nhu nhung o phai qua ra rat roi sao se tai the thi thich toi trong
tu va vao vay vi voi
chay gay sai loi sua
an and are bug code does fix how i in is it line my of on or the this to what why with wrong
""".split())

DEFAULT = {"notes": [
    {"id": "tran-int", "title": "Tràn kiểu int khi nhân hoặc cộng dồn", "groups": ["tran_so"], "lang": "",
     "keys": "int long long tran overflow nhan tich cong don signed integer 2^31",
     "body": "Kiểu int 32 bit chỉ chứa tới khoảng 2,1·10^9. Tích hai số cỡ 10^5 đã là 10^10, tổng 2·10^5 số cỡ 10^9 "
             "là 2·10^14. Tràn số có dấu là hành vi không xác định, UBSan báo signed-integer-overflow. Phép tính diễn "
             "ra bằng kiểu của toán hạng, nên gán kết quả vào biến long long sau khi đã nhân bằng int vẫn tràn: phải "
             "đổi kiểu một toán hạng trước khi tính.",
     "ask": "Giá trị lớn nhất của biểu thức ở dòng bị báo là bao nhiêu khi mọi số đều bằng giới hạn của đề?"},
    {"id": "dem-cap", "title": "Đếm cặp, đếm đoạn con vượt int", "groups": ["tran_so"], "lang": "",
     "keys": "dem cap doan con so cap n n-1 to hop ket qua lon",
     "body": "Số cặp chọn từ n phần tử là n(n-1)/2; với n = 2·10^5 khoảng 2·10^10, vượt int dù từng phần tử nhỏ. "
             "Biến đếm và biến kết quả cần đủ rộng cho giá trị lớn nhất của đáp án, không chỉ của input.",
     "ask": "Đáp án lớn nhất có thể của đề là bao nhiêu, và biến giữ đáp án có chứa nổi không?"},
    {"id": "dich-bit", "title": "Dịch bit vượt độ rộng kiểu", "groups": ["tran_so"], "lang": "cpp",
     "keys": "dich bit shift invalid-shift << >> 1 << 31 mask bitmask",
     "body": "Dịch trái số 1 kiểu int đi 31 bit trở lên là hành vi không xác định (UBSan báo invalid-shift hoặc "
             "tràn). Hằng 1 mặc định là int; muốn dịch tới bit 32 trở lên thì hằng phải là kiểu 64 bit.",
     "ask": "Số bit dịch lớn nhất ở dòng bị báo là bao nhiêu theo giới hạn đề?"},
    {"id": "chia-0", "title": "Mẫu số bằng 0 với input hợp lệ", "groups": ["chia_0"], "lang": "",
     "keys": "chia 0 zero division mau so phep chia lay du modulo % / divide",
     "body": "Chia hoặc lấy dư cho 0 làm chương trình dừng (C++: SIGFPE hoặc UBSan division-by-zero; Python: "
             "ZeroDivisionError). Mẫu số thường là hiệu, tổng hoặc số lượng tính từ input, ví dụ hiệu hai số bằng "
             "nhau hay số phần tử còn lại bằng 0. Cần tìm input hợp lệ làm mẫu bằng 0 rồi xét riêng trường hợp đó "
             "theo đúng yêu cầu của đề.",
     "ask": "Mẫu số ở dòng bị báo được tính từ những giá trị nào, và input hợp lệ nào làm nó bằng 0?"},
    {"id": "chi-so-bien", "title": "Chỉ số chạy lệch một (off-by-one)", "groups": ["bien_mang"], "lang": "",
     "keys": "chi so off by one a[i+1] a[n] vong lap i <= n vector index out of range heap buffer overflow bien",
     "body": "Mảng n phần tử đánh số 0..n-1. Vòng lặp dùng i <= n, hoặc đọc a[i + 1] khi i chạy tới n-1, sẽ đọc ra "
             "ngoài mảng; C++ có thể vẫn chạy và in rác, ASan báo buffer-overflow. Kiểm hai đầu của mọi vòng lặp: "
             "giá trị đầu tiên và cuối cùng của i, rồi chỉ số lớn nhất mà thân vòng lặp truy cập.",
     "ask": "Khi i nhận giá trị cuối cùng, câu lệnh ở dòng bị báo truy cập phần tử số mấy?"},
    {"id": "kich-thuoc-mang", "title": "Mảng khai báo nhỏ hơn giới hạn của đề", "groups": ["bien_mang", "de_quy"],
     "lang": "cpp", "keys": "kich thuoc mang tinh khai bao gioi han n max stack global buffer overflow out bounds "
             "index mang cuc bo toan cuc",
     "body": "Mảng phải có ít nhất số phần tử bằng giới hạn lớn nhất của đề (cộng thêm phần dùng cho chỉ số từ 1), "
             "không theo ví dụ. Mảng cục bộ lớn (vài trăm nghìn phần tử trở lên) nằm trên stack và có thể gây "
             "stack-overflow ngay khi vào hàm; mảng toàn cục hoặc vector không bị giới hạn này.",
     "ask": "Đề cho n tối đa bao nhiêu, và mảng ở dòng bị báo có bao nhiêu phần tử?"},
    {"id": "de-quy-sau", "title": "Đệ quy quá sâu", "groups": ["de_quy"], "lang": "",
     "keys": "de quy recursion sau stack overflow dfs recursionerror depth",
     "body": "Mỗi lời gọi đệ quy chiếm một khung trên stack. Đồ thị dạng đường thẳng hay dãy giảm dần có thể làm độ "
             "sâu bằng n, tức 10^5 tầng hoặc hơn: C++ báo stack-overflow, Python báo RecursionError (giới hạn mặc "
             "định khoảng 1000). Ước lượng độ sâu lớn nhất theo giới hạn đề; quá sâu thì viết lại bằng vòng lặp với "
             "ngăn xếp tự quản.",
     "ask": "Input nào làm đệ quy sâu nhất, và lúc đó sâu bao nhiêu tầng?"},
    {"id": "dieu-kien-dung", "title": "Đệ quy thiếu điều kiện dừng", "groups": ["de_quy"], "lang": "",
     "keys": "dieu kien dung base case de quy vo han goi lai",
     "body": "Hàm đệ quy cần một trường hợp cơ sở mà mọi nhánh đều tiến dần tới. Nếu có nhánh gọi lại với cùng tham "
             "số hoặc tham số không nhỏ đi, đệ quy chạy tới khi tràn stack.",
     "ask": "Với input phản ví dụ, tham số của các lời gọi đệ quy thay đổi thế nào qua từng tầng?"},
    {"id": "uoc-luong-tle", "title": "Ước lượng độ phức tạp từ giới hạn đề", "groups": ["tle"], "lang": "",
     "keys": "tle time limit cham do phuc tap toi uu big o n^2 n log n 10^8 phep tinh vong lap long nhau",
     "body": "Quy ước thường dùng: khoảng 10^8 phép tính đơn giản mỗi giây. Từ n lớn nhất suy ra độ phức tạp chấp "
             "nhận được: n tới 10^5 hoặc 2·10^5 cần O(n log n) hoặc O(n); n tới 5000 chịu được O(n^2); n tới 500 "
             "chịu được O(n^3); n tới 20 có thể duyệt 2^n. Hai vòng lặp lồng nhau trên n = 2·10^5 là 4·10^10 phép "
             "tính, quá giới hạn nhiều lần.",
     "ask": "Với n lớn nhất của đề, đoạn chạy nhiều nhất trong code thực hiện khoảng bao nhiêu phép tính?"},
    {"id": "nhap-xuat-cham", "title": "Nhập xuất chậm", "groups": ["tle"], "lang": "",
     "keys": "nhap xuat cin cout endl flush scanf input print sys stdin readline doc nhanh io",
     "body": "Với input vài trăm nghìn số, cách đọc ghi cũng tốn thời gian. C++: tắt đồng bộ với stdio cho cin/cout "
             "và dùng ký tự xuống dòng thay cho endl (endl đẩy bộ đệm mỗi lần). Python: input() và print() từng dòng "
             "chậm, nên đọc cả input một lần qua sys.stdin và gom output rồi in một lần.",
     "ask": "Chương trình đọc và in bao nhiêu dòng với input lớn nhất, và mỗi dòng đi qua lệnh nào?"},
    {"id": "tong-n-nhieu-test", "title": "Nhiều test: chi phí khởi tạo lại mỗi test", "groups": ["tle"], "lang": "",
     "keys": "nhieu test t test case tong n reset memset khoi tao lai mang moi test",
     "body": "Đề nhiều test thường giới hạn tổng n của các test, không giới hạn số test nhân với n lớn nhất. Xóa cả "
             "mảng cỡ giới hạn ở mỗi test (memset, gán lại toàn bộ) tốn t·N phép tính dù từng test nhỏ; chỉ xóa phần "
             "test đó dùng.",
     "ask": "Mỗi test, chương trình khởi tạo lại bao nhiêu phần tử, nhân với số test tối đa là bao nhiêu?"},
    {"id": "truong-hop-bien", "title": "Trường hợp biên của input", "groups": ["sai_ket_qua"], "lang": "",
     "keys": "bien n 1 nho nhat lon nhat bang nhau rong mot phan tu edge case truong hop dac biet",
     "body": "Nhiều lỗi chỉ lộ ở input biên: n = 1, mọi phần tử bằng nhau, giá trị bằng giới hạn dưới hoặc trên, xâu "
             "độ dài 1, dãy đã sắp xếp hoặc sắp ngược. Liệt kê các input này từ ràng buộc của đề, tự tính output "
             "đúng bằng tay rồi mới chạy code.",
     "ask": "Phản ví dụ thuộc loại input biên nào, và tính tay output đúng của nó ra sao?"},
    {"id": "reset-giua-test", "title": "Biến không được đặt lại giữa các test", "groups": ["sai_ket_qua"],
     "lang": "", "keys": "nhieu test reset dat lai bien toan cuc dem tong test sau sai test dau dung",
     "body": "Biến đếm, biến tổng hoặc mảng đánh dấu khai báo ngoài vòng lặp test sẽ giữ giá trị của test trước. "
             "Dấu hiệu: test đầu đúng, các test sau sai. Một lỗi cùng họ: thoát vòng đọc sớm bằng break khi đã biết "
             "đáp án, làm phần input còn lại của test bị đọc nhầm sang test sau.",
     "ask": "Trước khi xử lý test thứ hai, những biến nào còn mang giá trị của test thứ nhất?"},
    {"id": "khoi-tao-cuc-tri", "title": "Khởi tạo giá trị lớn nhất, nhỏ nhất", "groups": ["sai_ket_qua"], "lang": "",
     "keys": "max min khoi tao so am 0 vo cung lon nhat nho nhat so sanh < <=",
     "body": "Khởi tạo biến lớn nhất bằng 0 sai khi mọi số đều âm; khởi tạo nhỏ nhất bằng một hằng nhỏ hơn giới hạn "
             "đề cũng vậy. Dấu so sánh < và <= cho kết quả khác nhau khi có hai phần tử bằng nhau, nhất là khi đề "
             "hỏi vị trí đầu tiên hay cuối cùng.",
     "ask": "Giá trị khởi tạo của biến cực trị có nằm trong khoảng giá trị của đề không, và khi có hai phần tử bằng "
            "nhau thì code chọn phần tử nào?"},
    {"id": "chia-nguyen-am", "title": "Chia nguyên và lấy dư với số âm", "groups": ["sai_ket_qua"], "lang": "",
     "keys": "chia nguyen lay du so am modulo lam tron ceil floor % am",
     "body": "C++ làm tròn phép chia nguyên về 0 và cho số dư cùng dấu số bị chia: -7 / 2 = -3, -7 % 2 = -1. Python "
             "làm tròn xuống: -7 // 2 = -4, -7 % 2 = 1. Công thức làm tròn lên hay kiểm tra số lẻ bằng % 2 == 1 có "
             "thể sai với số âm.",
     "ask": "Biểu thức chia hoặc lấy dư trong code cho kết quả gì khi toán hạng âm?"},
    {"id": "so-thuc", "title": "Số thực và sai số làm tròn", "groups": ["sai_ket_qua"], "lang": "",
     "keys": "so thuc double float sai so sqrt pow lam tron == epsilon chu so thap phan",
     "body": "Phép tính số thực có sai số; so sánh bằng == giữa hai số thực có thể sai. Căn bậc hai hay lũy thừa trên "
             "số nguyên lớn (cỡ 10^18) qua double mất chính xác. Bài có đáp án nguyên thì nên tính hoàn toàn bằng số "
             "nguyên; bài in số thực thì kiểm số chữ số thập phân đề yêu cầu.",
     "ask": "Ở phản ví dụ, giá trị số thực trung gian là bao nhiêu và có đúng là số nguyên như mong đợi không?"},
    {"id": "tham-lam", "title": "Kiểm tra một lựa chọn tham lam", "groups": ["sai_ket_qua"], "lang": "",
     "keys": "tham lam greedy chon sap xep chung minh phan vi du trau brute",
     "body": "Một quy tắc tham lam đúng với ví dụ chưa chắc đúng mọi input. Cách kiểm: viết lời giải duyệt hết cho n "
             "nhỏ, so hai chương trình trên nhiều input ngẫu nhiên nhỏ; input đầu tiên cho kết quả khác là phản ví dụ "
             "của quy tắc.",
     "ask": "Trên phản ví dụ, lựa chọn đầu tiên của quy tắc tham lam là gì, và nó chặn mất lựa chọn tốt hơn nào?"},
    {"id": "dinh-dang-output", "title": "Định dạng output", "groups": ["sai_ket_qua"], "lang": "",
     "keys": "output in ra yes no hoa thuong dau cach xuong dong dinh dang",
     "body": "Đáp án đúng vẫn bị WA nếu in sai định dạng: chữ hoa thường khi đề không cho phép, thiếu xuống dòng giữa "
             "các test, in thêm chữ gợi ý như \"Nhap n:\", hay in số thực sai số chữ số.",
     "ask": "Output của bạn trên phản ví dụ khác output đúng ở ký tự nào?"},
    {"id": "chua-khoi-tao", "title": "Biến chưa khởi tạo, hàm thiếu return", "groups": ["loi_chay"], "lang": "cpp",
     "keys": "chua khoi tao uninitialized rac return thieu ham con tro null segmentation fault",
     "body": "Biến cục bộ C++ không tự bằng 0; đọc trước khi gán cho giá trị rác, có khi đúng trên máy mình nhưng sai "
             "trên máy chấm. Hàm có kiểu trả về mà một nhánh không return là hành vi không xác định. Con trỏ hoặc "
             "iterator trỏ ra ngoài vùng hợp lệ gây segmentation fault.",
     "ask": "Biến dùng ở dòng bị báo được gán giá trị ở đâu trước đó, trên mọi nhánh?"},
    {"id": "loi-python", "title": "Lỗi khi chạy thường gặp trong Python", "groups": ["loi_chay"], "lang": "python",
     "keys": "python traceback indexerror valueerror keyerror typeerror split int input",
     "body": "IndexError: chỉ số ra ngoài list. ValueError khi đổi sang int: dòng input có nhiều số mà code đọc như "
             "một số, hoặc ngược lại. KeyError: đọc dict bằng khóa chưa có. Traceback chỉ đúng dòng lỗi; đọc dòng cuối "
             "của traceback trước.",
     "ask": "Dòng cuối traceback báo lỗi gì, và giá trị của biến ở dòng đó trên phản ví dụ là gì?"},
]}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(_fold(text)) if t not in _STOP]


_WORD = re.compile(r"\w+")


def _forms(text: str) -> dict[str, set[str]]:
    """Từ đã bỏ dấu → các dạng có dấu xuất hiện trong text ("cap" → {"cấp"})."""
    out: dict[str, set[str]] = {}
    for w in _WORD.findall(unicodedata.normalize("NFC", text or "").lower()):
        out.setdefault(_fold(w), set()).add(w)
    return out


def _same_word(token: str, typed: dict[str, set[str]], written: dict[str, set[str]]) -> bool:
    """Từ của truy vấn có khớp từ của ghi chú không. Gõ có dấu thì phải đúng dấu, như phân loại ý định của hỏi đáp
    (nhánh ≠ nhanh): "nâng cấp nhanh hơn" từng kéo theo ghi chú "Đếm cặp…" (góp ý 20/11/2026). Gõ không dấu, từ của
    loại sanitizer, hay từ chỉ có trong từ khóa (viết không dấu) thì khớp mọi dạng."""
    forms = typed.get(token)
    if not forms or any(f.isascii() for f in forms):
        return True
    seen = written.get(token)
    return not seen or bool(forms & seen)


def _text(value, limit: int, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} phải là chữ")
    value = value.strip()
    if len(value) > limit:
        raise ValueError(f"{what} dài quá {limit} ký tự")
    return value


def normalize(data) -> dict:
    """Kiểm và chuẩn hóa kho gửi lên → {"notes": [...]}; sai → ValueError (câu tiếng Việt)."""
    notes = data.get("notes") if isinstance(data, dict) else None
    if not isinstance(notes, list):
        raise ValueError("Kho ghi chú phải có danh sách ghi chú")
    if len(notes) > MAX_NOTES:
        raise ValueError(f"Tối đa {MAX_NOTES} ghi chú")
    out, seen = [], set()
    for i, n in enumerate(notes, 1):
        if not isinstance(n, dict):
            raise ValueError(f"Ghi chú {i} không đúng định dạng")
        title = _text(n.get("title") or "", 80, f"Tên ghi chú {i}")
        body = _text(n.get("body") or "", 800, f"Nội dung ghi chú {i}")
        if not title or not body:
            raise ValueError(f"Ghi chú {i} cần có tên và nội dung")
        nid = _text(n.get("id") or f"ghi-chu-{i}", 40, f"Mã ghi chú {i}")
        if not _ID.fullmatch(nid):
            raise ValueError(f"Ghi chú {i}: mã chỉ gồm chữ thường không dấu, số và dấu gạch ngang")
        if nid in seen:
            raise ValueError(f"Ghi chú {i}: mã {nid!r} bị trùng")
        seen.add(nid)
        groups = n.get("groups") or []
        if not isinstance(groups, list) or any(g not in roadmap.SKILLS for g in groups):
            raise ValueError(f"Ghi chú {i}: nhóm lỗi không hợp lệ")
        lang = n.get("lang") or ""
        if lang not in _LANGS:
            raise ValueError(f"Ghi chú {i}: ngôn ngữ chỉ được để trống, cpp hoặc python")
        out.append({"id": nid, "title": title, "groups": [g for g in roadmap.SKILLS if g in groups], "lang": lang,
                    "keys": _text(n.get("keys") or "", 200, f"Từ khóa ghi chú {i}"), "body": body,
                    "ask": _text(n.get("ask") or "", 240, f"Câu tự kiểm tra ghi chú {i}")})
    return {"notes": out}


def load() -> tuple[dict, bool]:
    """(kho, có phải bản giảng viên sửa). Bản lưu hỏng, chưa có, hoặc không đọc được CSDL → DEFAULT."""
    from src import auth

    raw = auth.get_setting(KEY)
    if raw:
        try:
            return normalize(json.loads(raw)), True
        except ValueError:
            pass
    return normalize(DEFAULT), False


def save(data) -> dict:
    """Lưu bản giảng viên sửa; data = None → quay về DEFAULT."""
    from src import auth

    if data is None:
        auth.set_setting(KEY, "")
        return normalize(DEFAULT)
    kb = normalize(data)
    auth.set_setting(KEY, json.dumps(kb, ensure_ascii=False))
    return kb


def _query(question: str, run: dict) -> list[str]:
    """Câu hỏi + loại lỗi sanitizer: lượt chấm cho biết kiểu lỗi kể cả khi câu hỏi chỉ là "sao sai". Verdict không vào
    truy vấn (đã tính qua nhóm lỗi; chữ "WA" lại trùng nguyên văn trong một ghi chú)."""
    bugs = run.get("bugs") or []
    san = (bugs[0].get("sanitizer") if bugs else None) or (run.get("localization") or {}).get("sanitizer") or {}
    kind = str(san.get("kind") or "") if isinstance(san, dict) else ""
    return tokens(f"{question or ''} {kind}".replace("-", " "))


def retrieve(question: str, run: dict, notes: list[dict], *, intent: str = "", k: int = TOP_K) -> list[dict]:
    """≤ k ghi chú hợp nhất (kèm "score", và "matched" = số từ của truy vấn trúng tên hoặc từ khóa của ghi chú, phần
    người viết ghi chú chọn), điểm giảm dần. Ghi chú viết riêng cho ngôn ngữ khác bị bỏ qua. Câu hỏi về luồng chạy
    (explain_flow) không hỏi về lỗi: không cộng điểm nhóm lỗi, không thêm loại sanitizer vào truy vấn."""
    python = (run.get("submission") or {}).get("language") == "python"
    lang = "python" if python else "cpp"
    pool = [n for n in notes if n.get("lang") in ("", lang)]
    if not pool:
        return []
    groups = {roadmap.error_group(run)} | ({"tle"} if intent == "optimize" else set())
    query = set(_query(question, run))
    if intent in ("explain_flow", "concept"):  # chỉ xét chữ của câu hỏi: lỗi của lượt chấm không phải điều được hỏi
        groups, query = set(), set(tokens(question))
    docs = [tokens(" ".join([n["title"], n["keys"], n["keys"], n["body"]])) for n in pool]
    typed = _forms(question)
    avg = sum(map(len, docs)) / len(docs) or 1.0
    df: dict[str, int] = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    scored = []
    for note, d in zip(pool, docs):
        written = _forms(f"{note['title']} {note['body']}")
        hits = {t for t in query & set(d) if _same_word(t, typed, written)}
        score = GROUP_BOOST if groups & set(note["groups"]) else 0.0
        for t in hits:
            tf = d.count(t)
            idf = math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf * (_BM25_K1 + 1) / (tf + _BM25_K1 * (1 - _BM25_B + _BM25_B * len(d) / avg))
        if score >= MIN_SCORE:
            scored.append({**note, "score": round(score, 2),
                           "matched": len(hits & set(tokens(f"{note['title']} {note['keys']}")))})
    scored.sort(key=lambda n: -n["score"])  # sort ổn định: hòa điểm thì giữ thứ tự trong kho (ghi chú chung đặt trước)
    return [n for n in scored[:k] if n["score"] >= RELATIVE * scored[0]["score"]]


# ---------------------------------------------------------------- ghi chú của lớp (góp ý 17/11/2026)
# Giảng viên viết ghi chú riêng cho lớp mình (khóa settings "knowledge:class:<id>"); kho chung chỉ Quản trị sửa.
# Hỏi đáp của sinh viên tra ghi chú các lớp đang mở mà họ tham gia trước, rồi tới kho chung: hòa điểm thì ghi chú của
# lớp được chọn (retrieve giữ thứ tự trong kho).

CLASS_MAX = 30
SUGGEST_MAX = 5


def class_key(class_id: int) -> str:
    return f"{KEY}:class:{int(class_id)}"


def load_class(class_id: int) -> list[dict]:
    """Ghi chú của một lớp; chưa có hoặc bản lưu hỏng → []."""
    from src import auth

    raw = auth.get_setting(class_key(class_id))
    if raw:
        try:
            return normalize(json.loads(raw))["notes"]
        except ValueError:
            pass
    return []


def save_class(class_id: int, data) -> list[dict]:
    """Lưu ghi chú của lớp (thay cả danh sách); sai dạng hoặc quá CLASS_MAX → ValueError."""
    from src import auth

    kb = normalize(data)
    if len(kb["notes"]) > CLASS_MAX:
        raise ValueError(f"Mỗi lớp tối đa {CLASS_MAX} ghi chú")
    auth.set_setting(class_key(class_id), json.dumps(kb, ensure_ascii=False) if kb["notes"] else "")
    return kb["notes"]


def for_student(email: str | None) -> list[dict]:
    """Ghi chú của các lớp đang mở mà `email` tham gia; mã ghi chú thêm tiền tố lớp để không trùng kho chung."""
    from src import auth

    if not email:
        return []
    with auth._db() as con:
        ids = [r[0] for r in con.execute("SELECT c.id FROM classes c JOIN class_members m ON m.class_id = c.id"
                                          " WHERE m.email = ? AND c.archived = 0 ORDER BY c.id DESC", (email,)).fetchall()]
    return [{**n, "id": f"lop{cid}-{n['id']}"[:40]} for cid in ids for n in load_class(cid)]


def suggest(groups: list[dict], class_notes: list[dict], pool: list[dict]) -> list[dict]:
    """Gợi ý cho giảng viên từ nhóm lỗi lớp hay mắc (progress.overview → groups, đã xếp theo số sinh viên): mỗi nhóm có
    sinh viên mắc mà lớp chưa có ghi chú nào thì đề xuất ghi chú đầu tiên của kho chung thuộc nhóm đó (khác mã, khác
    tên với ghi chú của lớp). Giảng viên bấm thêm thì mới thành ghi chú của lớp, không tự thêm."""
    have = {n["id"] for n in class_notes} | {n["title"].casefold() for n in class_notes}
    covered = {g for n in class_notes for g in n["groups"]}
    out = []
    for g in sorted((g for g in groups if g.get("students") and g["group"] not in covered), key=lambda g: -g["students"]):
        note = next((n for n in pool if g["group"] in n["groups"] and n["id"] not in have
                     and n["title"].casefold() not in have), None)
        if note:
            out.append({"group": g["group"], "label": g.get("label") or g["group"], "students": g["students"],
                        "note": note})
            have.add(note["id"])
        if len(out) >= SUGGEST_MAX:
            break
    return out
