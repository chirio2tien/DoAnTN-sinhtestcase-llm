#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

static ll fib[57];
static int cnt;
static int best;

static int parts(ll x) {
    int c = 0;
    for (int i = cnt - 1; i >= 0; i--)
        if (fib[i] <= x) {
            x -= fib[i];
            c++;
        }
    return c;
}

static void go(int i, ll sum, ll mask, int used) {
    if (i < 0) {
        ll half = sum / 2;
        if (mask == 0 && sum % 2 == 0) best = min(best, used + 2 * parts(half));
        return;
    }
    int width = 64 - __builtin_clzll(fib[i]);
    if (mask >> width) return;
    if (fib[i] <= sum) go(i - 1, sum - fib[i], mask ^ fib[i], used + 1);
    go(i - 1, sum, mask, used);
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        ll m, n;
        cin >> m >> n;
        cnt = 1;
        fib[0] = 1;
        for (ll x = 1, y = 2; y <= m; tie(x, y) = make_pair(y, x + y)) fib[cnt++] = y;
        best = INT_MAX;
        go(cnt - 1, m, n, 0);
        cout << (best == INT_MAX ? -1 : best) << "\n";
    }
}
