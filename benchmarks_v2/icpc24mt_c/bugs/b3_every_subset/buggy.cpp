#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;
static int n, a[100], most[501];

static long long extend(int i, long long lcm_) {
    if (i == n) return lcm_;
    long long total = extend(i + 1, lcm_);
    int x = a[i];
    vector<pair<int, int>> saved;
    for (int p = 2; p <= x; p++) {
        int power = 1;
        while (x % p == 0) {
            x /= p;
            power *= p;
        }
        if (power > max(1, most[p])) {
            saved.push_back({p, most[p]});
            lcm_ = lcm_ * (power / max(1, most[p])) % M;
            most[p] = power;
        }
    }
    total += extend(i + 1, lcm_);
    for (auto [p, old] : saved) most[p] = old;
    return total % M;
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        scanf("%d", &n);
        for (int i = 0; i < n; i++) scanf("%d", &a[i]);
        printf("%lld\n", (extend(0, 1) - 1 + M) % M);
    }
}
