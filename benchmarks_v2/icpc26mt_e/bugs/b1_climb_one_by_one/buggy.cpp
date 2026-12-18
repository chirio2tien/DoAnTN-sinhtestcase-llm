#include <bits/stdc++.h>
using namespace std;

const int N = 400005, LOG = 18;
static int up[LOG][N], cost[N], leader[N];
static long long crates[N];

static int find(int x) {
    while (leader[x] != x) x = leader[x] = leader[leader[x]];
    return x;
}

int main() {
    int n, q;
    scanf("%d %d", &n, &q);
    for (int i = 1; i <= n; i++) scanf("%lld", &crates[i]);
    vector<array<int, 3>> roads(n - 1);
    for (auto& [w, u, v] : roads) scanf("%d %d %d", &u, &v, &w);
    sort(roads.begin(), roads.end());
    for (int i = 1; i < 2 * n; i++) leader[i] = i;
    int nodes = n;
    for (auto [w, u, v] : roads) {
        u = find(u);
        v = find(v);
        nodes++;
        leader[u] = leader[v] = up[0][u] = up[0][v] = nodes;
        cost[nodes] = w;
        crates[nodes] = crates[u] + crates[v];
    }
    while (q--) {
        int v;
        long long k;
        scanf("%d %lld", &v, &k);
        if (crates[v] >= k) {
            puts("0");
            continue;
        }
        while (v && crates[v] < k) v = up[0][v];
        printf("%d\n", v ? cost[v] : -1);
    }
}
