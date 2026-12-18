#include <bits/stdc++.h>
using namespace std;

static int par[105];

static int root(int x) {
    while (par[x] != x) x = par[x];
    return x;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int n, a, b;
        string s;
        cin >> n >> a >> b >> s;
        for (int i = 1; i <= n + 1; i++) par[i] = i;
        for (int len = a; len <= b; len++)
            for (int i = 1; i + len <= n + 1; i++) par[root(i + len)] = root(i);
        s = "1" + s + "1";
        vector<int> odd(n + 2, 0);
        for (int i = 1; i <= n + 1; i++)
            if (s[i] != s[i - 1]) odd[root(i)] ^= 1;
        bool ok = count(odd.begin(), odd.end(), 1) == 0;
        cout << (ok ? "YES" : "NO") << "\n";
    }
}
