#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    int tests;
    scanf("%d", &tests);
    while (tests--) {
        int n;
        scanf("%d", &n);
        ll base = 0, best = 0;
        for (int i = 0; i < n; i++) {
            ll t, v;
            scanf("%lld %lld", &t, &v);
            base += v * v;
            best = max(best, t * (t + 2 * v));
        }
        printf("%lld\n", base + best);
    }
}
