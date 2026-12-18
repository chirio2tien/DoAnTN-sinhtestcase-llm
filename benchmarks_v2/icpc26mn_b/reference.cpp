#include <bits/stdc++.h>
using namespace std;

typedef long long Num;

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c != '-' && c < '0') c = getchar_unlocked();
    bool negative = c == '-';
    if (negative) c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return negative ? -x : x;
}

int main() {
    int n = readInt(), m = readInt(), p = readInt(), q = readInt(), l = readInt();
    int stepY = p + 1, stepX = (m + 1) * stepY;
    // Trong mỗi hộp, năng lượng là base + a * x + b * y + c * z; bốn hệ số được cộng bằng mảng hiệu ba chiều
    vector<array<Num, 4>> sum((n + 1) * stepX);
    while (q--) {
        int lo[3], hi[3];
        for (int& v : lo) v = readInt() - 1;
        for (int& v : hi) v = readInt();
        int s = readInt(), a = readInt(), b = readInt(), c = readInt();
        Num plane[4] = {(Num)(s - a * lo[0] - b * lo[1] - c * lo[2]), (Num)a, (Num)b, (Num)c};
        for (int corner = 0; corner < 8; corner++) {
            int x = corner & 1 ? hi[0] : lo[0], y = corner & 2 ? hi[1] : lo[1], z = corner & 4 ? hi[2] : lo[2];
            auto& cell = sum[x * stepX + y * stepY + z];
            for (int i = 0; i < 4; i++)
                if (__builtin_popcount(corner) % 2) cell[i] -= plane[i];
                else cell[i] += plane[i];
        }
    }
    for (int axis = 0; axis < 3; axis++) {
        int step = axis == 0 ? stepX : axis == 1 ? stepY : 1;
        for (int x = axis == 0; x < n; x++)
            for (int y = axis == 1; y < m; y++)
                for (int z = axis == 2; z < p; z++) {
                    int at = x * stepX + y * stepY + z;
                    for (int i = 0; i < 4; i++) sum[at][i] += sum[at - step][i];
                }
    }
    while (l--) {
        int x = readInt() - 1, y = readInt() - 1, z = readInt() - 1;
        auto& cell = sum[x * stepX + y * stepY + z];
        Num energy = cell[0] + cell[1] * x + cell[2] * y + cell[3] * z;
        printf("%lld\n", (long long)energy);
    }
}
