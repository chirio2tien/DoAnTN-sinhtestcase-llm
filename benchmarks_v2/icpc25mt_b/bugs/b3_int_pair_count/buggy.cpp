#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<vector<pair<int, int>>> adj(n + 1);
    for (int i = 1; i < n; i++) {
        int u, v, w;
        scanf("%d %d %d", &u, &v, &w);
        adj[u].push_back({v, w});
        adj[v].push_back({u, w});
    }
    vector<int> order = {1}, luck(n + 1), parent(n + 1);
    for (int i = 0; i < (int)order.size(); i++)
        for (auto [v, w] : adj[order[i]])
            if (v != parent[order[i]]) {
                parent[v] = order[i];
                luck[v] = luck[order[i]] ^ w;
                order.push_back(v);
            }
    long long total = 0;
    for (int b = 0; b < 26; b++) {
        int ones = 0;
        for (int v = 1; v <= n; v++) ones += luck[v] >> b & 1;
        total += (long long)(ones * (n - ones)) << b;
    }
    printf("%lld\n", total);
}
