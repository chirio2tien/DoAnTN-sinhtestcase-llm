#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<int> a(n);
        for (int& x : a) cin >> x;
        int best = INT_MAX;
        for (int skip = 0; skip < n - 1; skip++) {
            int lo = INT_MAX, hi = INT_MIN;
            for (int i = 0; i < n; i++) {
                if (i == skip) continue;
                lo = min(lo, a[i]);
                hi = max(hi, a[i]);
            }
            best = min(best, hi - lo);
        }
        cout << best << "\n";
    }
}
