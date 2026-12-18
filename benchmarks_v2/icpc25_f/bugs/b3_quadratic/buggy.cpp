#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<long long> a(n);
        for (auto& x : a) scanf("%lld", &x);
        long long ans = 0, pre = 0;
        for (int i = 0; i < n; i++) {
            long long cur = 0;
            for (int j = i; j < n; j++) {
                cur = max(cur, 0LL) + a[j];
                ans = max(ans, pre + cur);
            }
            pre += a[i];
        }
        printf("%lld\n", ans);
    }
}
