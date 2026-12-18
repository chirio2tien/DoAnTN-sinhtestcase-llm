#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int n, m, q;
        cin >> n >> m >> q;
        long long left = LLONG_MAX, right = LLONG_MIN, bottom = LLONG_MAX, top = LLONG_MIN;
        auto cover = [&](long long x1, long long y1, long long x2, long long y2) {
            left = min(left, x1);
            bottom = min(bottom, y1);
            right = max(right, x2);
            top = max(top, y2);
        };
        for (int i = 0; i < n; i++) {
            long long x, y;
            cin >> x >> y;
            cover(x, y, x, y);
        }
        for (int i = 0; i < m; i++) {
            long long x1, y1, x2, y2;
            cin >> x1 >> y1 >> x2 >> y2;
            cover(x1, y1, x2, y2);
        }
        for (int i = 0; i < q; i++) {
            long long x, y, r;
            cin >> x >> y >> r;
            cover(max(0LL, x - r), max(0LL, y - r), x + r, y + r);
        }
        long long side = max(right - left, top - bottom);
        cout << side * side << "\n";
    }
}
