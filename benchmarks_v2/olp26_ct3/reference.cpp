#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    ll n, d, g, r, q;
    cin >> n >> d >> g >> r >> q;
    ll period = g + r;
    vector<ll> x(n), phases;
    for (ll& v : x) {
        cin >> v;
        phases.push_back(v % period);
    }
    sort(phases.begin(), phases.end());
    phases.erase(unique(phases.begin(), phases.end()), phases.end());
    int size = phases.size();
    vector<int> tree(2 * size, n);
    auto query = [&](ll lo, ll hi) {
        int best = n;
        int a = lower_bound(phases.begin(), phases.end(), lo) - phases.begin() + size;
        int b = lower_bound(phases.begin(), phases.end(), hi) - phases.begin() + size;
        for (; a < b; a /= 2, b /= 2) {
            if (a & 1) best = min(best, tree[a++]);
            if (b & 1) best = min(best, tree[--b]);
        }
        return best;
    };
    vector<ll> rest(n + 1);
    // Đi từ vị trí from lúc time, trả về thời điểm tới trường
    auto walk = [&](ll from, ll time) {
        ll shift = ((time - from) % period + period) % period;
        ll lo = (g - shift + period) % period, hi = period - shift;
        int i = lo < hi ? query(lo, hi) : min(query(lo, period), query(0, hi));
        if (i == n) return time + d - from;
        ll reach = time + x[i] - from;
        return (reach + period - 1) / period * period + rest[i];
    };
    for (int i = n - 1; i >= 0; i--) {
        rest[i] = walk(x[i], 0);
        int p = lower_bound(phases.begin(), phases.end(), x[i] % period) - phases.begin() + size;
        tree[p] = i;
        for (p /= 2; p >= 1; p /= 2) tree[p] = min(tree[2 * p], tree[2 * p + 1]);
    }
    while (q--) {
        ll s;
        cin >> s;
        cout << walk(0, s) << " ";
    }
    cout << "\n";
}
