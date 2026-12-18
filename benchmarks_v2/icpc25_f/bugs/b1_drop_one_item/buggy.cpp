#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        long long pre = 0, worst = 0, ans = 0;
        for (int i = 0; i < n; i++) {
            long long x;
            scanf("%lld", &x);
            pre += x;
            worst = min(worst, x);
            ans = max(ans, pre - worst);
        }
        printf("%lld\n", ans);
    }
}
