#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;
static long long fact[200005], inv[200005];

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, q;
    string s;
    cin >> n >> q >> s;
    s = " " + s;
    fact[0] = inv[0] = inv[1] = 1;
    for (int i = 1; i <= n; i++) fact[i] = fact[i - 1] * i % M;
    for (int i = 2; i <= n; i++) inv[i] = (M - M / i) * inv[M % i] % M;
    for (int i = 1; i <= n; i++) inv[i] = inv[i - 1] * inv[i] % M;
    while (q--) {
        int l, r;
        cin >> l >> r;
        int lit = 0, free = 0, gap = 0;
        for (int i = l; i <= r; i++) {
            if (s[i] == '1') {
                lit++;
                free += gap / 2;
                gap = 0;
            } else {
                gap++;
            }
        }
        free += gap / 2;
        cout << fact[lit + free] * inv[lit] % M * inv[free] % M << "\n";
    }
}
