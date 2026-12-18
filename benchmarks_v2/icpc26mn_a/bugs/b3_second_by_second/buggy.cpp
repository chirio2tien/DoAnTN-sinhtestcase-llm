#include <bits/stdc++.h>
using namespace std;

static long long position(long long size, long long start, long long speed, long long t) {
    long long period = 2 * (size - 1);
    long long p = start - 1;
    while (t--) p = ((p + speed) % period + period) % period;
    return 1 + min(p, period - p);
}

int main() {
    long long n, m, x, y, vx, vy;
    int q;
    cin >> n >> m >> x >> y >> vx >> vy >> q;
    while (q--) {
        long long t;
        scanf("%lld", &t);
        printf("%lld %lld\n", position(n, x, vx, t), position(m, y, vy, t));
    }
}
