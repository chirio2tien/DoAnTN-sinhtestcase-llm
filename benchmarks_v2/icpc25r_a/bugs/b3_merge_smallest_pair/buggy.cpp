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
        auto cost = [&](int a, int b) { return (s[b] - s[a]) * (h[b] - h[a]); };
        vector<int> prev(n + 1), next(n + 1);
        set<pair<long long, int>> joints;
        for (int i = 0; i <= n; i++) prev[i] = i - 1, next[i] = i + 1;
        for (int i = 1; i < n; i++) joints.insert({cost(i - 1, i + 1), i});
        for (int step = 0; step < n - k; step++) {
            int i = joints.begin()->second;
            joints.erase(joints.begin());
            int a = prev[i], b = next[i];
            if (a > 0) {
                joints.erase({cost(prev[a], i), a});
                joints.insert({cost(prev[a], b), a});
            }
            if (b < n) {
                joints.erase({cost(i, next[b]), b});
                joints.insert({cost(a, next[b]), b});
            }
            next[a] = b;
            prev[b] = a;
        }
        long long ans = 0;
        for (int a = 0; a < n; a = next[a]) ans = max(ans, cost(a, next[a]));
        printf("%lld\n", ans);
    }
}
