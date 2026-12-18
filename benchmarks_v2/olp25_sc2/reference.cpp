#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

struct Branch {
    ll depth, diameter;
    int to;
};

struct Info {
    ll first = 0, second = 0, inside = 0;
    void add(ll depth, ll diameter) {
        if (depth > first) swap(depth, first);
        second = max(second, depth);
        inside = max(inside, diameter);
    }
    void merge(const Info& o) {
        add(o.first, o.inside);
        add(o.second, 0);
    }
    ll longest() const { return max(inside, first + second); }
};

const int N = 200005, LOG = 18;
static vector<pair<int, int>> adj[N];
static vector<Branch> deep[N], wide[N];
static int up[LOG][N], level[N], cost[N], id[N];
static Info jump[LOG][N];

static void attach(int u, Branch b) {
    auto put = [&](vector<Branch>& v, size_t keep, auto better) {
        v.insert(find_if(v.begin(), v.end(), [&](const Branch& o) { return better(b, o); }), b);
        if (v.size() > keep) v.pop_back();
    };
    put(deep[u], 4, [](const Branch& a, const Branch& c) { return a.depth > c.depth; });
    put(wide[u], 3, [](const Branch& a, const Branch& c) { return a.diameter > c.diameter; });
}

// Các nhánh quanh u, trừ nhánh về phía x và y
static Info around(int u, int x, int y) {
    Info r;
    for (const Branch& b : deep[u])
        if (b.to != x && b.to != y) r.add(b.depth, 0);
    for (const Branch& b : wide[u])
        if (b.to != x && b.to != y) r.add(0, b.diameter);
    return r;
}

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return x;
}

int main() {
    int t = readInt();
    while (t--) {
        int n = readInt();
        for (int i = 1; i <= n; i++) {
            adj[i].clear();
            deep[i].clear();
            wide[i].clear();
        }
        for (int i = 1; i < n; i++) {
            int u = readInt(), v = readInt(), w = readInt();
            adj[u].push_back({v, w});
            adj[v].push_back({u, w});
        }
        // Đánh số lại các trạm theo thứ tự BFS để truy cập bộ nhớ gần nhau
        vector<int> order = {0, 1};
        up[0][1] = level[1] = 0;
        id[1] = 1;
        for (int u = 1; u <= n; u++) {
            int parent = order[up[0][u]];
            for (auto [v, w] : adj[order[u]])
                if (v != parent) {
                    id[v] = order.size();
                    up[0][id[v]] = u;
                    cost[id[v]] = w;
                    level[id[v]] = level[u] + 1;
                    order.push_back(v);
                }
        }
        for (int v = n; v > 1; v--) {
            Info sub = around(v, 0, 0);
            attach(up[0][v], {sub.first + cost[v], sub.longest(), v});
        }
        for (int v = 2; v <= n; v++) {
            int p = up[0][v];
            jump[0][v] = around(p, v, up[0][p]);
            Info rest = around(p, v, 0);
            attach(v, {rest.first + cost[v], rest.longest(), p});
        }
        for (int j = 1; j < LOG; j++)
            for (int v = 1; v <= n; v++) {
                int mid = up[j - 1][v];
                up[j][v] = mid ? up[j - 1][mid] : 0;
                if (up[j][v] == 0) continue;
                jump[j][v] = jump[j - 1][v];
                jump[j][v].merge(jump[j - 1][mid]);
            }
        int q = readInt();
        while (q--) {
            int x = id[readInt()], y = id[readInt()];
            if (level[x] < level[y]) swap(x, y);
            Info ans = around(x, up[0][x], 0);
            int gap = level[x] - level[y];
            for (int j = 0; j < LOG && gap > 1; j++)
                if ((gap - 1) >> j & 1) {
                    ans.merge(jump[j][x]);
                    x = up[j][x];
                }
            if (gap > 0 && up[0][x] == y) {
                ans.merge(around(y, x, 0));
            } else {
                if (gap > 0) {
                    ans.merge(jump[0][x]);
                    x = up[0][x];
                }
                ans.merge(around(y, up[0][y], 0));
                for (int j = LOG - 1; j >= 0; j--)
                    if (up[j][x] != up[j][y]) {
                        ans.merge(jump[j][x]);
                        ans.merge(jump[j][y]);
                        x = up[j][x];
                        y = up[j][y];
                    }
                ans.merge(around(up[0][x], x, y));
            }
            printf("%lld\n", ans.longest());
        }
    }
}
