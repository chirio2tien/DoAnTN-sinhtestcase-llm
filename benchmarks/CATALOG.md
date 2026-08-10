# Catalog benchmark ≤1600

| ID | CF | Rating | Bug type | Status |
|----|----|--------|----------|--------|
| p001_example | 4A Watermelon | 800 | edge w=2 | ready |
| p002_elephant | 617A Elephant | 800 | missing ceil(x/5) | ready |
| p003_domino | 50A Domino piling | 800 | quên /2 | ready |
| p004_bananas | 546A Soldier and Bananas | 800 | thiếu max(0,…) | ready |
| p005_bear | 791A Bear and Big Brother | 800 | a<b thay vì a≤b | ready |

Thêm bài: copy một thư mục `p00x_*`, thay `problem.md`, `buggy.cpp`, `bug_info.md`, `constraints.yaml`, `reference.cpp`.
`reference.cpp` chỉ để chấm oracle accuracy — pipeline không đọc.

Offline oracle registry trong `src/solver/brute.py` nhận diện các bài trên khi không có API key.
