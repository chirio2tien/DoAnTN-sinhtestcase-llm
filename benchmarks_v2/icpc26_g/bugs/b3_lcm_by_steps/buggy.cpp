#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<long long> b(n + 1, 1), a(n + 1);
        for (int i = 1; i < n; i++) cin >> b[i];
        for (int i = 1; i <= n; i++) {
            long long x = b[i - 1], y = b[i];
            a[i] = x;
            while (a[i] % y != 0) a[i] += x;
        }
        bool ok = true;
        for (int i = 1; i < n; i++) ok &= __gcd(a[i], a[i + 1]) == b[i];
        if (!ok) {
            cout << -1 << "\n";
            continue;
        }
        for (int i = 1; i <= n; i++) cout << a[i] << " \n"[i == n];
    }
}
