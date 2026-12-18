#include <bits/stdc++.h>
using namespace std;

const int N = 100005;
static int child[N][26], fail[N], shorter[N], len[N];
static long long weight[N], tree_[N];

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, q, nodes = 1;
    cin >> n >> q;
    for (int i = 0; i < n; i++) {
        string s;
        long long c;
        cin >> s >> c;
        int v = 0;
        for (char ch : s) {
            int& next = child[v][ch - 'a'];
            if (next == 0) next = nodes++;
            v = next;
        }
        len[v] = s.size();
        weight[v] = c;
    }
    // shorter[v]: mẫu dài nhất là hậu tố thật sự của v
    queue<int> order;
    for (int v : child[0])
        if (v) order.push(v);
    while (!order.empty()) {
        int v = order.front();
        order.pop();
        shorter[v] = len[fail[v]] ? fail[v] : shorter[fail[v]];
        for (int c = 0; c < 26; c++) {
            int u = child[v][c];
            if (u) {
                fail[u] = child[fail[v]][c];
                order.push(u);
            } else {
                child[v][c] = child[fail[v]][c];
            }
        }
    }
    string t;
    cin >> t;
    int m = t.size();
    vector<vector<pair<int, int>>> ask(m + 1);
    vector<long long> answer(q);
    for (int i = 0; i < q; i++) {
        int l, r;
        cin >> l >> r;
        ask[r].push_back({l, i});
    }
    long long total = 0;
    int v = 0;
    for (int r = 1; r <= m; r++) {
        v = child[v][t[r - 1] - 'a'];
        for (int u = len[v] ? v : shorter[v]; u; u = shorter[u]) {
            total += weight[u];
            for (int i = r - len[u] + 1; i <= m; i += i & -i) tree_[i] += weight[u];
        }
        for (auto [l, id] : ask[r]) {
            answer[id] = total;
            for (int i = l - 1; i > 0; i -= i & -i) answer[id] -= tree_[i];
        }
    }
    for (long long x : answer) cout << x << "\n";
}
