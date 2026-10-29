// Quá thời gian: thử mọi đoạn bằng tổng tiền tố, O(n^2) → n = 10^5 cần ~5·10^9 phép (TLE). Đúng ở n nhỏ.
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<long long> pre(n + 1, 0);
    for (int i = 1; i <= n; i++) {
        long long x;
        scanf("%lld", &x);
        pre[i] = pre[i - 1] + x;
    }
    long long best = LLONG_MIN;
    for (int l = 1; l <= n; l++)
        for (int r = l; r <= n; r++)
            best = max(best, pre[r] - pre[l - 1]);
    printf("%lld\n", best);
    return 0;
}
