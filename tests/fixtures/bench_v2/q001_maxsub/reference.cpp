#include <bits/stdc++.h>
int main() {
    int n;
    std::scanf("%d", &n);
    long long best = LLONG_MIN, cur = 0;
    for (int i = 0; i < n; i++) {
        long long x;
        std::scanf("%lld", &x);
        cur = std::max(cur + x, x);
        best = std::max(best, cur);
    }
    std::printf("%lld\n", best);
}
