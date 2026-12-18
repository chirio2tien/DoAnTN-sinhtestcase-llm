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
        int tolls = 0;
        for (int i = 0; i < m; i++) {
            int u, v;
            scanf("%d %d", &u, &v);
            tolls += district[u] != district[v];
        }
        printf("%d\n", tolls);
    }
}
