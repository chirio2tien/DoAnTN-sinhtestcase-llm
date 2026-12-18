#include <bits/stdc++.h>
using namespace std;

static int n, x[10], y[10];

static int gap(int i, int j) { return abs(x[i] - x[j]) + abs(y[i] - y[j]); }

// total[mask]: nhiên liệu ít nhất để tàu của một đảo chở hết các mỏ trong mask
static vector<int> plan(int island) {
    static int fuel[256][8];
    vector<int> total(1 << n, INT_MAX);
    total[0] = 0;
    for (int mask = 1; mask < 1 << n; mask++) {
        int load = __builtin_popcount(mask);
        for (int i = 0; i < n; i++) {
            if (!(mask >> i & 1)) continue;
            int before = mask ^ (1 << i);
            fuel[mask][i] = before ? INT_MAX : 0;
            for (int j = 0; j < n; j++)
                if (before >> j & 1) fuel[mask][i] = min(fuel[mask][i], fuel[before][j] + (load - 1) * gap(j, i));
            total[mask] = min(total[mask], fuel[mask][i] + load * gap(i, island));
        }
    }
    return total;
}

int main() {
    cin >> n;
    for (int i = 0; i < n + 2; i++) cin >> x[i] >> y[i];
    vector<int> a = plan(n), b = plan(n + 1);
    int best = INT_MAX, all = (1 << n) - 1;
    for (int mask = 0; mask <= all; mask++) best = min(best, a[mask] + b[all ^ mask]);
    cout << best << "\n";
}
