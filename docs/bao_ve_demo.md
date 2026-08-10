# Kịch bản demo bảo vệ 3 phút (v4)

1. **Mở UI** — nhấn mạnh: đầu vào chỉ code + đề CF, không cần đáp án.
2. **Tải đề 4A** + hiện sample — ingest.
3. **Chạy pipeline** — solver sinh brute ẩn, verify sample, không hiện đáp án.
4. **CFG 3D** — click node `edge_w2` → stdin `2`.
5. **Bug report** — mismatch YES vs NO; LLM giải thích thiếu `w>2`.
6. **Chỉ khi xin gợi ý / 100%** — mới mở đáp án (nút khóa).

Câu chốt: “Sinh test = BVA + random ràng buộc + special + coverage-guided trong Docker; LLM không sinh test, chỉ giải thích; đáp án không spoil khi đang debug.”