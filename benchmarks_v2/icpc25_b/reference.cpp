#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

struct Line {
    ll m, b;
    ll at(ll x) const { return m * x + b; }
};

// Đường giữa không bao giờ lớn nhất
static bool useless(const Line& p, const Line& q, const Line& r) {
    return (__int128)(r.b - p.b) * (p.m - q.m) >= (__int128)(q.b - p.b) * (p.m - r.m);
}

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
        sort(a.begin(), a.end());
        vector<Line> hull = {{0, 0}};
        for (int i = 0; i < n;) {
            ll t = a[i].first, dp = 0;
            for (; i < n && a[i].first == t; i++) {
                ll v = a[i].second, x = t + v;
                int lo = 0, hi = (int)hull.size() - 1;
                while (lo < hi) {
                    int mid = (lo + hi) / 2;
                    if (hull[mid].at(x) >= hull[mid + 1].at(x)) hi = mid;
                    else lo = mid + 1;
                }
                dp = max(dp, hull[lo].at(x) + t * t + 2 * v * t);
            }
            best = max(best, dp);
            Line line = {-2 * t, dp + t * t};
            while (hull.size() > 1 && useless(hull[hull.size() - 2], hull.back(), line)) hull.pop_back();
            hull.push_back(line);
        }
        printf("%lld\n", base + best);
    }
}
