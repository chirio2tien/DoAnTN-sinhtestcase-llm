#include <bits/stdc++.h>
using namespace std;

static int core(int x) {
    for (int d = 2; d * d <= x; d++)
        while (x % (d * d) == 0) x /= d * d;
    return x;
}

int main() {
    int n;
    scanf("%d", &n);
    vector<int> a(n);
    long long ans = 0;
    for (int i = 0; i < n; i++) {
        scanf("%d", &a[i]);
        a[i] = core(a[i]);
        for (int j = 0; j < i; j++)
            if (a[i] == a[j]) ans++;
    }
    printf("%lld\n", ans);
}
