#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        long long m;
        string key;
        cin >> n >> m >> key;
        long long l = 0, r = 0;
        bool ok = true;
        for (char c : key) {
            if (c == '<') {
                l = max(2 * l, 1LL);
                r = min(2 * r + 1, m - 1);
            } else if (c == '>') {
                l = max(2 * l, m) - m;
                r = min(2 * r + 1, 2 * m - 2) - m;
            } else if (l == 0) {
                r = 0;
            } else if (r == m - 1) {
                l = r;
            } else {
                ok = false;
            }
            if (l > r) ok = false;
            if (!ok) break;
        }
        if (!ok) {
            cout << "impossible\n";
            continue;
        }
        string s(n, '?');
        for (int i = 0; i < n; i++) {
            long long x = l, y = r;
            for (int j = n - 1; j > i; j--) {
                if (key[j] == '=') continue;
                if (key[j] == '>') x += m, y += m;
                x /= 2;
                y /= 2;
            }
            if (key[i] == '=') {
                s[i] = x == 0 ? '0' : '1';
                continue;
            }
            if (key[i] == '>') x += m, y += m;
            if (x == y) s[i] = '0' + x % 2;
        }
        cout << s << "\n";
    }
}
