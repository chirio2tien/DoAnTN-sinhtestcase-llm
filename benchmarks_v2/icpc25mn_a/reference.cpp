#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        ll c, d;
        scanf("%d %lld %lld", &n, &c, &d);
        vector<ll> a(n), b(n);
        for (ll& x : a) scanf("%lld", &x);
        for (ll& x : b) scanf("%lld", &x);
        // Cuối cùng a nằm trong [p, p + c], b nằm trong [q, q + d]
        ll p = *max_element(a.begin(), a.end()) - c;
        ll q = *max_element(b.begin(), b.end()) - d;
        ll low = LLONG_MAX, high = LLONG_MIN;
        for (int i = 0; i < n; i++) {
            low = min(low, a[i] - b[i]);
            high = max(high, a[i] - b[i]);
        }
        if (high - low > c + d) {
            puts("-1");
            continue;
        }
        if (q - p > c - high) p = q - (c - high);
        if (p - q > d + low) q = p - (d + low);
        ll total = 0;
        for (int i = 0; i < n; i++) total += max({0LL, p - a[i], q - b[i]});
        printf("%lld\n", total);
    }
}
