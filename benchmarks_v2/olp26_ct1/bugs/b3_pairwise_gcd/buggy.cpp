#include <bits/stdc++.h>
using namespace std;

static long long f[1000001];

int main() {
    int m, n, q;
    scanf("%d %d %d", &m, &n, &q);
    vector<int> a(m), b(n);
    for (int& x : a) scanf("%d", &x);
    for (int& x : b) scanf("%d", &x);
    for (int x : a)
        for (int y : b) f[__gcd(x, y)]++;
    while (q--) {
        int d;
        scanf("%d", &d);
        printf("%lld ", f[d]);
    }
    puts("");
}
