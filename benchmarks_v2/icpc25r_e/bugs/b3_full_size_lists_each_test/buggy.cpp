#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, m;
        scanf("%d %d", &n, &m);
        vector<int> district(n + 1);
        for (int i = 1; i <= n; i++) scanf("%d", &district[i]);
        vector<vector<int>> roads(100001);
        for (int i = 0; i < m; i++) {
            int u, v;
            scanf("%d %d", &u, &v);
            roads[u].push_back(v);
        }
        int tolls = 0;
        for (int u = 1; u <= n; u++)
            for (int v : roads[u]) tolls += district[u] % 2 != district[v] % 2;
        printf("%d\n", tolls);
    }
}
