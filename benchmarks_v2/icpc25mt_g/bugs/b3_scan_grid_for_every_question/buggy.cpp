#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, m, q;
    cin >> n >> m >> q;
    vector<string> g(n);
    for (string& s : g) cin >> s;
    vector<vector<int>> stones(n + 1, vector<int>(m));
    for (int i = 0; i < n; i++)
        for (int j = 0; j < m; j++) stones[i + 1][j] = stones[i][j] + (g[i][j] == '#');
    while (q--) {
        int w, h, k;
        cin >> w >> h >> k;
        long long total = 0;
        for (int i = w; i <= n; i++) {
            int run = 0;
            for (int j = 0; j < m; j++) {
                run = stones[i][j] - stones[i - w][j] <= k ? run + 1 : 0;
                total += run >= h;
            }
        }
        cout << total << "\n";
    }
}
