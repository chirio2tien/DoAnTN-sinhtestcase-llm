#include <bits/stdc++.h>
using namespace std;

typedef long long ll;
const int BITS = 20, FULL = 1 << BITS;
static ll above[FULL], one[FULL];

static void countTuples(ll* count, int size) {
    for (int m = 0; m < FULL; m++) {
        ll ways = __builtin_popcount(m) % 2 ? -1 : 1;
        for (int i = 0; i < size; i++) ways *= above[m];
        count[m] = ways;
    }
    for (int b = 0; b < BITS; b++)
        for (int m = 0; m < FULL; m++)
            if (m >> b & 1) count[m] += count[m ^ (1 << b)];
}

int main() {
    int n;
    ll k;
    scanf("%d %lld", &n, &k);
    vector<int> a(n);
    for (int& x : a) {
        scanf("%d", &x);
        above[x]++;
    }
    for (int b = 0; b < BITS; b++)
        for (int m = 0; m < FULL; m++)
            if (!(m >> b & 1)) above[m] += above[m | 1 << b];
    countTuples(one, 1);
    int mask = FULL - 1;
    vector<int> chosen;
    for (int left = 3; left >= 0; left--) {
        int i = 0;
        for (; i < n; i++) {
            ll ways = 0;
            int now = mask & a[i];
            if (left == 0) ways = now == 0;
            if (left == 1) ways = one[now];
            if (left == 2)
                for (int x : a) ways += one[now & x];
            if (left == 3)
                for (int x : a)
                    for (int y : a) ways += one[now & x & y];
            if (k <= ways) break;
            k -= ways;
        }
        if (i == n) {
            puts("-1");
            return 0;
        }
        chosen.push_back(i + 1);
        mask &= a[i];
    }
    printf("%d %d %d %d\n", chosen[0], chosen[1], chosen[2], chosen[3]);
}
