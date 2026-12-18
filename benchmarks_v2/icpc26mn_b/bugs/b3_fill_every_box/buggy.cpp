#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, m, p, q, l;
    scanf("%d %d %d %d %d", &n, &m, &p, &q, &l);
    vector<long long> energy(n * m * p);
    while (q--) {
        int x1, y1, z1, x2, y2, z2, s, a, b, c;
        scanf("%d %d %d %d %d %d %d %d %d %d", &x1, &y1, &z1, &x2, &y2, &z2, &s, &a, &b, &c);
        for (int x = x1; x <= x2; x++)
            for (int y = y1; y <= y2; y++)
                for (int z = z1; z <= z2; z++) energy[((x - 1) * m + y - 1) * p + z - 1] += s + (long long)a * (x - x1) + b * (y - y1) + c * (z - z1);
    }
    while (l--) {
        int x, y, z;
        scanf("%d %d %d", &x, &y, &z);
        printf("%lld\n", energy[((x - 1) * m + y - 1) * p + z - 1]);
    }
}
