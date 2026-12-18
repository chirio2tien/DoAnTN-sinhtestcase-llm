#include <bits/stdc++.h>
using namespace std;

int main() {
    int q;
    scanf("%d", &q);
    while (q--) {
        int n;
        long long k;
        scanf("%d %lld", &n, &k);
        // Sau tầng t, mọi điểm có tọa độ chia hết cho 2^(n - t) đã có trạm
        int t = 1;
        while (((1LL << t) - 1) * ((1LL << t) - 1) < k) t++;
        long long half = 1LL << (t - 1), full = 2 * half - 1, step = 1LL << (n - t);
        long long index = k - (half - 1) * (half - 1) - 1;
        // Hàng lẻ có full điểm mới, hàng chẵn chỉ có half điểm mới ở cột lẻ
        long long row = index / (full + half) * 2 + 1, rest = index % (full + half), col;
        if (rest < full) {
            col = rest + 1;
        } else {
            row++;
            col = 2 * (rest - full) + 1;
        }
        printf("%lld %lld\n", row * step, col * step);
    }
}
