#include <bits/stdc++.h>
using namespace std;

int main() {
    int q;
    scanf("%d", &q);
    while (q--) {
        int n;
        long long k;
        scanf("%d %lld", &n, &k);
        int t = 1;
        while (((1LL << t) - 1) * ((1LL << t) - 1) < k) t++;
        long long half = 1LL << (t - 1), full = 2 * half - 1, step = 1LL << (n - t);
        long long index = k - (half - 1) * (half - 1) - 1;
        long long row = 1, col = 1;
        while (index--) {
            col += row % 2 ? 1 : 2;
            if (col > full) {
                row++;
                col = 1;
            }
        }
        printf("%lld %lld\n", row * step, col * step);
    }
}
