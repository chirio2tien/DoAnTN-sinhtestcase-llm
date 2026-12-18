#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, k;
        scanf("%d %d", &n, &k);
        vector<long long> h(n + 1), s(n + 1);
        for (int i = 1; i <= n; i++) scanf("%lld", &h[i]);
        for (int i = 1; i <= n; i++) {
            scanf("%lld", &s[i]);
            s[i] += s[i - 1];
        }
        const long long INF = LLONG_MAX;
        vector<long long> dp(n + 1, INF);
        dp[0] = 0;
        for (int step = 0; step < k; step++) {
            for (int i = n; i >= 1; i--) {
                dp[i] = INF;
                for (int j = step; j < i; j++)
                    if (dp[j] < INF) dp[i] = min(dp[i], max(dp[j], (s[i] - s[j]) * (h[i] - h[j])));
            }
            dp[0] = INF;
        }
        printf("%lld\n", dp[n]);
    }
}
