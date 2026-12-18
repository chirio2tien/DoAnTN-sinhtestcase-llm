#include <bits/stdc++.h>
using namespace std;

const int N = 200000;
static int a[N], left_[N];
static unsigned long long open_[N], pre[N + 1];

int main() {
    int n;
    scanf("%d", &n);
    for (int i = 0; i < n; i++) {
        scanf("%d", &a[i]);
        left_[a[i]]++;
    }
    mt19937_64 rng(712367);
    for (int i = 0; i < n; i++) {
        int x = a[i];
        unsigned long long w = --left_[x] == 0 ? open_[x] : rng();
        open_[x] ^= w;
        pre[i + 1] = pre[i] ^ w;
    }
    sort(pre, pre + n + 1);
    long long ans = 0;
    for (int i = 0, j = 0; i <= n; i = j) {
        while (j <= n && pre[j] == pre[i]) j++;
        ans += 1LL * (j - i) * (j - i - 1) / 2;
    }
    printf("%lld\n", ans);
}
