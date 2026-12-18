#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;
const int COLORS = 13;

static vector<int> adj[5005];
static int parent_[5005];
static long long full[5005][COLORS], lacking[5005][COLORS][COLORS];

int main() {
    int n;
    cin >> n;
    for (int i = 1; i < n; i++) {
        int u, v;
        cin >> u >> v;
        adj[u].push_back(v);
        adj[v].push_back(u);
    }
    vector<int> order = {1};
    for (int i = 0; i < (int)order.size(); i++)
        for (int v : adj[order[i]])
            if (v != parent_[order[i]]) {
                parent_[v] = order[i];
                order.push_back(v);
            }
    // full[v][c]: v có màu c, các con đủ mọi màu nhỏ hơn c
    // lacking[v][c][m]: các con chỉ thiếu đúng màu m
    for (int i = n - 1; i >= 0; i--) {
        int v = order[i];
        for (int c = 0; c < COLORS && c <= (int)adj[v].size(); c++) {
            vector<long long> avoid(1 << c, 1), sum(1 << c);
            for (int u : adj[v]) {
                if (u == parent_[v]) continue;
                long long weight[COLORS], all = 0;
                for (int e = 0; e < COLORS; e++) {
                    weight[e] = e == c ? 0 : (full[u][e] + (c < e ? lacking[u][e][c] : 0)) % M;
                    all += weight[e];
                }
                for (int mask = 0; mask < 1 << c; mask++) {
                    if (mask > 0) sum[mask] = sum[mask & (mask - 1)] + weight[__builtin_ctz(mask)];
                    avoid[mask] = (all - sum[mask]) % M * avoid[mask] % M;
                }
            }
            for (int mask = 0; mask < 1 << c; mask++) {
                int sign = __builtin_popcount(mask) % 2 ? -1 : 1;
                full[v][c] += sign * avoid[mask];
                for (int m = 0; m < c; m++)
                    if (mask >> m & 1) lacking[v][c][m] -= sign * avoid[mask];
            }
            full[v][c] = (full[v][c] % M + M) % M;
            for (int m = 0; m < c; m++) lacking[v][c][m] = (lacking[v][c][m] % M + M) % M;
        }
    }
    long long ans = 0;
    for (int c = 0; c < COLORS; c++) ans += full[1][c];
    cout << ans % M << "\n";
}
