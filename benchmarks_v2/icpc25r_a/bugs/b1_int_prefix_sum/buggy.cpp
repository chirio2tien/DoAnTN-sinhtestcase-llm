#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, k;
        scanf("%d %d", &n, &k);
        vector<long long> h(n + 1);
        vector<int> s(n + 1);
        for (int i = 1; i <= n; i++) scanf("%lld", &h[i]);
        for (int i = 1; i <= n; i++) {
            scanf("%d", &s[i]);
            s[i] += s[i - 1];
        }
        long long lo = 0, hi = s[n] * h[n];
        for (int i = 1; i <= n; i++) lo = max(lo, (s[i] - s[i - 1]) * (h[i] - h[i - 1]));
        while (lo < hi) {
            long long mid = (lo + hi) / 2;
            int groups = 1, first = 0;
            for (int i = 1; i <= n; i++)
                if ((s[i] - s[first]) * (h[i] - h[first]) > mid) {
                    groups++;
                    first = i - 1;
                }
            if (groups <= k) hi = mid;
            else lo = mid + 1;
        }
        printf("%lld\n", lo);
    }
}
