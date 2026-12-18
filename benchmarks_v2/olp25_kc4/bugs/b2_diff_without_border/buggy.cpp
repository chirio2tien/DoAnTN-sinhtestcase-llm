#include <bits/stdc++.h>
using namespace std;

typedef unsigned long long ull;

static int same[1002][1002];
static ull diff[1001][1001];

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return x;
}

int main() {
    int n = readInt(), m = readInt(), p = readInt();
    mt19937_64 rng(20251211);
    vector<ull> weight(m + 1);
    for (ull& w : weight) w = rng();
    while (p--) {
        int i = readInt(), j = readInt(), x = readInt(), y = readInt(), c = readInt();
        diff[i][j] += weight[c];
        diff[x + 1][j] -= weight[c];
        diff[i][y + 1] -= weight[c];
        diff[x + 1][y + 1] += weight[c];
    }
    vector<pair<ull, int>> cells;
    for (int i = 1; i <= n; i++)
        for (int j = 1; j <= n; j++) {
            diff[i][j] += diff[i - 1][j] + diff[i][j - 1] - diff[i - 1][j - 1];
            cells.push_back({diff[i][j], i * 1002 + j});
        }
    sort(cells.begin(), cells.end());
    for (size_t l = 0, r; l < cells.size(); l = r) {
        for (r = l; r < cells.size() && cells[r].first == cells[l].first;) r++;
        for (size_t k = l; k < r; k++) same[cells[k].second / 1002][cells[k].second % 1002] = r - l;
    }
    string out;
    for (int q = readInt(); q > 0; q--) {
        int u = readInt(), v = readInt();
        out += to_string(same[u][v]) + "\n";
    }
    fputs(out.c_str(), stdout);
}
