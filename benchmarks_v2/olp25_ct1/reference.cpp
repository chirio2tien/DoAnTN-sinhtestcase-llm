#include <bits/stdc++.h>
using namespace std;

const int V = 1000000;
static int core[V + 1], cnt[V + 1];

int main() {
    for (int i = 1; i <= V; i++) core[i] = i;
    for (int d = 2; d * d <= V; d++)
        for (int m = d * d; m <= V; m += d * d)
            while (core[m] % (d * d) == 0) core[m] /= d * d;
    int n;
    scanf("%d", &n);
    long long ans = 0;
    while (n--) {
        int x;
        scanf("%d", &x);
        ans += cnt[core[x]]++;
    }
    printf("%lld\n", ans);
}
