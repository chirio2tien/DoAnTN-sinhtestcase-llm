#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<int> a(n), total(n + 1, 0);
    for (int& x : a) {
        scanf("%d", &x);
        total[x]++;
    }
    long long ans = 0;
    vector<int> cnt(n + 1);
    for (int l = 0; l < n; l++) {
        fill(cnt.begin(), cnt.end(), 0);
        int missing = 0;
        for (int r = l; r < n; r++) {
            int x = a[r];
            if (cnt[x] == 0) missing++;
            if (++cnt[x] == total[x]) missing--;
            if (missing == 0) ans++;
        }
    }
    printf("%lld\n", ans);
}
