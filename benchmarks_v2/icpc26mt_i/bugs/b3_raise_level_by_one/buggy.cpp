#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<ll> a(n + 1);
        ll sum = 0, highest = 0;
        for (int i = 1; i <= n; i++) {
            cin >> a[i];
            sum += a[i];
            highest = max(highest, a[i]);
        }
        vector<vector<int>> adj(n + 1);
        for (int i = 1; i < n; i++) {
            int u, v;
            cin >> u >> v;
            adj[u].push_back(v);
            adj[v].push_back(u);
        }
        vector<int> order = {1}, parent(n + 1);
        for (int i = 0; i < (int)order.size(); i++)
            for (int v : adj[order[i]])
                if (v != parent[order[i]]) {
                    parent[v] = order[i];
                    order.push_back(v);
                }
        vector<ll> slope(n + 1, 1), base(n + 1);
        for (int i = n - 1; i >= 0; i--) {
            int v = order[i];
            base[v] -= a[v];
            slope[parent[v]] -= slope[v];
            base[parent[v]] -= base[v];
        }
        ll level = highest;
        if (slope[1] == 0) {
            while (base[1] == 0) {
                bool low = false, stuck = false;
                for (int v = 2; v <= n; v++)
                    if (slope[v] * level + base[v] < 0) (slope[v] > 0 ? low : stuck) = true;
                if (!low || stuck) break;
                level++;
            }
        } else if (base[1] % slope[1] == 0) {
            level = -base[1] / slope[1];
        } else {
            level = -1;
        }
        bool ok = level >= highest && slope[1] * level + base[1] == 0;
        for (int v = 2; v <= n && ok; v++) ok = slope[v] * level + base[v] >= 0;
        cout << (ok ? (n * level - sum) / 2 : -1) << "\n";
    }
}
