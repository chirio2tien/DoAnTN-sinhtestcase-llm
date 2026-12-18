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
                r = min(2 * r + 1, 2 * m - 1) - m;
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
        for (int i = n - 1; i >= 0; i--) {
            if (key[i] == '=') {
                s[i] = l == 0 ? '0' : '1';
                continue;
            }
            if (key[i] == '>') l += m, r += m;
            if (l == r) s[i] = '0' + l % 2;
            l /= 2;
            r /= 2;
        }
        cout << s << "\n";
    }
}
