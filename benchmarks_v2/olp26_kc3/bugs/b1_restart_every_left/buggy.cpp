#include <bits/stdc++.h>
using namespace std;

static int before[1005][1005];

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, m, k;
    cin >> n >> m >> k;
    vector<string> g(n);
    for (auto& s : g) cin >> s;
    if (n > m) {
        vector<string> h(m, string(n, '0'));
        for (int i = 0; i < n; i++)
            for (int j = 0; j < m; j++) h[j][i] = g[i][j];
        g = h;
        swap(n, m);
    }
    for (int i = 0; i < n; i++) {
        int last = -1;
        for (int j = 0; j < m; j++) {
            before[i][j] = last;
            if (g[i][j] == '1') last = j;
        }
    }
    int best = -1;
    for (int u = 0; u < n; u++) {
        vector<int> cnt(m), who(m);
        for (int v = u; v < n; v++) {
            for (int j = 0; j < m; j++)
                if (g[v][j] == '1') cnt[j]++, who[j] = v;
            for (int l = 0; l < m; l++) {
                int sum = 0;
                for (int r = l; r < m; r++) {
                    if (cnt[r] > 1 || (cnt[r] == 1 && before[who[r]][r] >= l)) break;
                    sum += cnt[r];
                    if (sum > k) break;
                    if (sum == k) best = max(best, (v - u + 1) * (r - l + 1));
                }
            }
        }
    }
    cout << best << "\n";
}
