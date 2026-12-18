#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

const ll M = 1000000007;
const int N = 300005;
static vector<int> adj[N];
static int color[N], parent_[N], size_[N], heavy[N], tin[N], at[N], members[N], seen[N];
static ll inv[N];

int main() {
    int n;
    scanf("%d", &n);
    for (int i = 1; i <= n; i++) {
        scanf("%d", &color[i]);
        members[color[i]]++;
    }
    for (int i = 1; i < n; i++) {
        int u, v;
        scanf("%d %d", &u, &v);
        adj[u].push_back(v);
        adj[v].push_back(u);
    }
    inv[1] = 1;
    for (int i = 2; i <= n; i++) inv[i] = (M - M / i) * inv[M % i] % M;
    vector<int> order = {1};
    for (int i = 0; i < (int)order.size(); i++) {
        int u = order[i];
        for (int v : adj[u])
            if (v != parent_[u]) {
                parent_[v] = u;
                order.push_back(v);
            }
    }
    for (int i = n - 1; i >= 0; i--) {
        int u = order[i];
        size_[u]++;
        size_[parent_[u]] += size_[u];
        if (u != 1 && size_[u] > size_[heavy[parent_[u]]]) heavy[parent_[u]] = u;
    }
    size_[0] = 0;
    for (int u : order) {
        at[tin[u]] = u;
        int next = tin[u] + 1 + size_[heavy[u]];
        if (heavy[u]) tin[heavy[u]] = tin[u] + 1;
        for (int v : adj[u])
            if (v != parent_[u] && v != heavy[u]) {
                tin[v] = next;
                next += size_[v];
            }
    }
    ll total = 0, cur = 0;
    auto add = [&](int u) {
        int c = color[u];
        if (c == 0) return;
        cur = (cur + (members[c] - 2 * seen[c] - 1) * inv[members[c]]) % M;
        seen[c]++;
    };
    for (int i = n - 1; i >= 0; i--) {
        int top = order[i];
        if (i > 0 && heavy[parent_[top]] == top) continue;
        int len = 1;
        while (heavy[at[tin[top] + len - 1]]) len++;
        for (int j = len - 1; j >= 0; j--) {
            int u = at[tin[top] + j];
            add(u);
            for (int p = tin[u] + 1 + size_[heavy[u]]; p < tin[u] + size_[u]; p++) add(at[p]);
            if (u != 1) total += cur;
        }
        for (int p = tin[top]; p < tin[top] + size_[top]; p++) seen[color[at[p]]] = 0;
        cur = 0;
    }
    printf("%lld\n", (total % M + M) * 2 % M);
}
