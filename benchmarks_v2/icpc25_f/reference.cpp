#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        long long pre = 0;         // tổng tiền tố
        long long best = 0;        // tiền tố tốt nhất tính tới trước phần tử đang xét
        long long seg = -4e18;     // tiền tố tốt nhất cộng một đoạn kết thúc tại phần tử đang xét
        long long ans = 0;
        for (int i = 0; i < n; i++) {
            long long x;
            scanf("%lld", &x);
            seg = max(seg, best) + x;
            pre += x;
            best = max(best, pre);
            ans = max({ans, pre, seg});
        }
        printf("%lld\n", ans);
    }
}
