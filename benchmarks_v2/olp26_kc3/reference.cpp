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
            int l = 0, sum = 0;
            for (int r = 0; r < m; r++) {
                if (cnt[r] > 1) {
                    l = r + 1;
                    sum = 0;
                    continue;
                }
                sum += cnt[r];
                if (cnt[r] == 1)
                    while (l <= before[who[r]][r]) sum -= cnt[l++];
                while (sum > k) sum -= cnt[l++];
                if (sum == k && l <= r) best = max(best, (v - u + 1) * (r - l + 1));
            }
        }
    }
    cout << best << "\n";
}
