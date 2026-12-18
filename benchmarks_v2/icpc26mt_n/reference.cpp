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
    // last[i]: đèn gần nhất ở bên trái (kể cả i), pairs[i]: số cặp ô trống giữa các đèn trong 1..i
    vector<int> lanterns(n + 2), last(n + 2), next(n + 2, n + 1), pairs(n + 2);
    for (int i = 1; i <= n; i++) {
        bool lit = s[i] == '1';
        lanterns[i] = lanterns[i - 1] + lit;
        last[i] = lit ? i : last[i - 1];
        pairs[i] = pairs[i - 1];
        if (lit && last[i - 1] > 0) pairs[i] += (i - last[i - 1] - 1) / 2;
    }
    for (int i = n; i >= 1; i--) next[i] = s[i] == '1' ? i : next[i + 1];
    while (q--) {
        int l, r;
        cin >> l >> r;
        int lit = lanterns[r] - lanterns[l - 1], free = 0;
        if (lit > 0) {
            int first = next[l], end = last[r];
            free = (first - l) / 2 + (r - end) / 2 + pairs[end] - pairs[first];
        }
        cout << fact[lit + free] * inv[lit] % M * inv[free] % M << "\n";
    }
}
