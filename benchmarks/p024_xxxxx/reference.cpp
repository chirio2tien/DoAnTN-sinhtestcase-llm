#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n, x;
        cin >> n >> x;
        vector<int> a(n);
        long long total = 0;
        for (int& v : a) {
            cin >> v;
            total += v;
        }
        if (total % x != 0) {
            cout << n << "\n";
            continue;
        }
        int l = -1, r = -1;
        for (int i = 0; i < n; i++) {
            if (a[i] % x != 0) {
                if (l == -1) l = i;
                r = i;
            }
        }
        if (l == -1) cout << -1 << "\n";
        else cout << max(n - 1 - l, r) << "\n";
    }
    return 0;
}
