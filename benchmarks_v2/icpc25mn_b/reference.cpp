#include <bits/stdc++.h>
using namespace std;

const int N = 150005, LOG = 17, BATCH = 512;

static vector<int> adj[N], rev[N];
static int up[LOG][N], depth[N], root_[N], notUp[N], notDown[N], comp[N];
static bool seen[N];
static bitset<BATCH> reach[N];

int main() {
    int n, m;
    scanf("%d %d", &n, &m);
    for (int i = 0; i < m; i++) {
        int u, v;
        scanf("%d %d", &u, &v);
        adj[u].push_back(v);
        rev[v].push_back(u);
    }
    // Thành phần liên thông mạnh, đánh số theo thứ tự tô-pô
    vector<int> order;
    vector<pair<int, size_t>> stack_;
    for (int s = 1; s <= n; s++) {
        if (seen[s]) continue;
        seen[s] = true;
        stack_.push_back({s, 0});
        while (!stack_.empty()) {
            int u = stack_.back().first;
            if (stack_.back().second == adj[u].size()) {
                order.push_back(u);
                stack_.pop_back();
                continue;
            }
            int v = adj[u][stack_.back().second++];
            if (!seen[v]) {
                seen[v] = true;
                stack_.push_back({v, 0});
            }
        }
    }
    int comps = 0;
    for (int i = n - 1; i >= 0; i--) {
        if (comp[order[i]]) continue;
        comp[order[i]] = ++comps;
        vector<int> todo = {order[i]};
        while (!todo.empty()) {
            int u = todo.back();
            todo.pop_back();
            for (int v : rev[u])
                if (!comp[v]) {
                    comp[v] = comps;
                    todo.push_back(v);
                }
        }
    }
    vector<pair<int, int>> links;
    for (int u = 1; u <= n; u++)
        for (int v : adj[u])
            if (comp[u] != comp[v]) links.push_back({comp[u], comp[v]});
    sort(links.begin(), links.end());
    links.erase(unique(links.begin(), links.end()), links.end());

    for (int v = 1; v <= n; v++) {
        root_[v] = v;
        for (int j = 0; j < LOG; j++) up[j][v] = v;
    }
    int q;
    scanf("%d", &q);
    vector<bool> answer;
    vector<array<int, 3>> far;
    while (q--) {
        int type, x, y;
        scanf("%d %d %d", &type, &x, &y);
        if (type == 1) {
            int v = ++n;
            root_[v] = root_[x];
            depth[v] = depth[x] + 1;
            notUp[v] = notUp[x] + (y == 0);
            notDown[v] = notDown[x] + (y == 1);
            up[0][v] = x;
            for (int j = 1; j < LOG; j++) up[j][v] = up[j - 1][up[j - 1][v]];
            continue;
        }
        if (root_[x] == root_[y]) {
            int a = x, b = y;
            if (depth[a] < depth[b]) swap(a, b);
            for (int j = LOG - 1; j >= 0; j--)
                if (depth[a] - (1 << j) >= depth[b]) a = up[j][a];
            for (int j = LOG - 1; j >= 0 && a != b; j--)
                if (up[j][a] != up[j][b]) {
                    a = up[j][a];
                    b = up[j][b];
                }
            if (a != b) a = up[0][a];
            answer.push_back(notUp[x] == notUp[a] && notDown[y] == notDown[a]);
            continue;
        }
        answer.push_back(false);
        if (notUp[x] == 0 && notDown[y] == 0) far.push_back({comp[root_[x]], comp[root_[y]], (int)answer.size() - 1});
    }
    for (size_t from = 0; from < far.size(); from += BATCH) {
        size_t to = min(far.size(), from + BATCH);
        for (int c = 1; c <= comps; c++) reach[c].reset();
        for (size_t i = from; i < to; i++) reach[far[i][0]].set(i - from);
        for (auto& [u, v] : links) reach[v] |= reach[u];
        for (size_t i = from; i < to; i++) answer[far[i][2]] = reach[far[i][1]][i - from];
    }
    for (bool ok : answer) puts(ok ? "Yes" : "No");
}
