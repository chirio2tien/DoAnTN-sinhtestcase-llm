#include <bits/stdc++.h>
int main() {
    int n;
    std::scanf("%d", &n);
    long long best = LLONG_MIN;
    int cur = 0;
    for (int i = 0; i < n; i++) {
        int x;
        std::scanf("%d", &x);
        cur = std::max(cur + x, x);
        best = std::max(best, (long long)cur);
    }
    std::printf("%lld\n", best);
}
