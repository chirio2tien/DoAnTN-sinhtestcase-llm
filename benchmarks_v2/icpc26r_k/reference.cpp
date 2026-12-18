#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;
const int LARGEST = 134217728;
static int k, p;
static vector<int> inverse, blocks;

static long long power(long long b, long long e) {
    long long r = 1;
    for (; e > 0; e /= 2, b = b * b % M)
        if (e % 2) r = r * b % M;
    return r;
}

// Tổng các số từ a tới b, chia cho số đèn lồng j
static long long share(long long a, long long b, int j) { return (a + b) * (b - a + 1) / 2 % M * inverse[j] % M; }

// Tổng giá trung bình một đèn lồng của mọi món giá k..x
static long long upTo(int x) {
    int j = min(x / k, p);
    return j == 0 ? 0 : (blocks[j] + share((long long)j * k, x, j)) % M;
}

int main() {
    int q;
    scanf("%d %d %d", &q, &k, &p);
    int most = min(LARGEST / k, p);
    inverse.assign(most + 1, 1);
    blocks.assign(most + 1, 0);
    for (int j = 2; j <= most; j++) inverse[j] = (M - M / j) * inverse[M % j] % M;
    for (int j = 1; j < most; j++) blocks[j + 1] = (blocks[j] + share((long long)j * k, (j + 1LL) * k - 1, j)) % M;
    map<int, int> menu;
    long long total = 0, dishes = 0;
    while (q--) {
        int l, r;
        scanf("%d %d", &l, &r);
        auto it = menu.upper_bound(l);
        if (it != menu.begin() && prev(it)->second >= l) it--;
        for (; it != menu.end() && it->first <= r; it = menu.erase(it)) {
            total += M - (upTo(it->second) + M - upTo(it->first - 1)) % M;
            dishes -= it->second - it->first + 1;
            l = min(l, it->first);
            r = max(r, it->second);
        }
        menu[l] = r;
        total = (total + upTo(r) + M - upTo(l - 1)) % M;
        dishes += r - l + 1;
        printf("%lld\n", total * power(dishes, M - 2) % M);
    }
}
