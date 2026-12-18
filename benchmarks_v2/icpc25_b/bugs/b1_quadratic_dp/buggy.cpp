#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    int tests;
    scanf("%d", &tests);
    while (tests--) {
        int n;
        scanf("%d", &n);
        vector<pair<ll, ll>> a(n);
        ll base = 0, best = 0;
        for (auto& [t, v] : a) {
            scanf("%lld %lld", &t, &v);
            base += v * v;
        }
        a.push_back({0, 0});
        sort(a.begin(), a.end());
        vector<ll> dp(n + 1);
        for (int i = 1; i <= n; i++) {
            for (int j = 0; j < i; j++) {
                ll d = a[i].first - a[j].first;
                dp[i] = max(dp[i], dp[j] + d * (d + 2 * a[i].second));
            }
            best = max(best, dp[i]);
        }
        printf("%lld\n", base + best);
    }
}
