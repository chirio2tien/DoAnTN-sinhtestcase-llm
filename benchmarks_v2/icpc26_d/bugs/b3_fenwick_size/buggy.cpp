#include <bits/stdc++.h>
using namespace std;

static int bit[200000], n;

static void add(int i, int d) {
    for (i++; i <= n; i += i & -i) bit[i] += d;
}

static int below(int i) {
    int s = 0;
    for (; i > 0; i -= i & -i) s += bit[i];
    return s;
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        scanf("%d", &n);
        vector<vector<int>> adj(n);
        for (int i = 1; i < n; i++) {
            int u, v;
            scanf("%d %d", &u, &v);
            adj[u].push_back(v);
            adj[v].push_back(u);
        }
        for (auto& x : adj) sort(x.begin(), x.end());
        vector<int> parent(n, -1), next(n, 0), largest(n, -1), waiting;
        long long ans = 0;
        vector<int> stack = {0};
        while (!stack.empty()) {
            int u = stack.back();
            if (next[u] < (int)adj[u].size()) {
                int v = adj[u][next[u]++];
                if (v == parent[u]) continue;
                parent[v] = u;
                largest[u] = v;
                ans += below(v);
                for (int w : waiting) ans += v > largest[w];
                waiting.clear();
                add(v, 1);
                stack.push_back(v);
            } else {
                stack.pop_back();
                if (u != 0) {
                    add(u, -1);
                    waiting.push_back(u);
                }
            }
        }
        printf("%lld\n", ans);
    }
}
