#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<int> a(n), total(n + 1, 0), seen(n + 1, 0);
    for (int& x : a) {
        scanf("%d", &x);
        total[x]++;
    }
    vector<long long> pre(n + 1, 0);
    for (int i = 0; i < n; i++) {
        long long x = a[i];
        long long w = ++seen[x] == total[x] ? -x * x * (total[x] - 1) : x * x;
        pre[i + 1] = pre[i] + w;
    }
    sort(pre.begin(), pre.end());
    long long ans = 0;
    for (int i = 0, j = 0; i <= n; i = j) {
        while (j <= n && pre[j] == pre[i]) j++;
        ans += 1LL * (j - i) * (j - i - 1) / 2;
    }
    printf("%lld\n", ans);
}
