#include <bits/stdc++.h>
using namespace std;

const int N = 100001;
static vector<int> adj[N];
static int up[1][N], in[N], out[N];

static bool above(int u, int v) { return in[u] <= in[v] && out[v] <= out[u]; }

int main() {
    int n, q;
    scanf("%d %d", &n, &q);
    for (int i = 1; i < n; i++) {
        int u, v;
        scanf("%d %d", &u, &v);
        adj[u].push_back(v);
        adj[v].push_back(u);
    }
    up[0][1] = 1;
    vector<int> stack_ = {1};
    int clock_ = 0;
    while (!stack_.empty()) {
        int u = stack_.back();
        if (in[u] == 0) in[u] = ++clock_;
        if (adj[u].empty()) {
            out[u] = clock_;
            stack_.pop_back();
            continue;
        }
        int v = adj[u].back();
        adj[u].pop_back();
        if (v == up[0][u]) continue;
        up[0][v] = u;
        stack_.push_back(v);
    }
    while (q--) {
        int x, y, z;
        scanf("%d %d %d", &x, &y, &z);
        int top = x;
        if (!above(top, z)) {
            while (!above(top, z)) top = up[0][top];
        }
        bool ok = above(top, y) && (above(y, x) || above(y, z));
        puts(ok ? "YES" : "NO");
    }
}
