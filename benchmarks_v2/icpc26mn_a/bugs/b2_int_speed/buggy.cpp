#include <bits/stdc++.h>
using namespace std;

static long long position(int size, int start, int speed, int t) {
    int period = 2 * (size - 1);
    int p = (start - 1 + speed * t) % period;
    if (p < 0) p += period;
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
