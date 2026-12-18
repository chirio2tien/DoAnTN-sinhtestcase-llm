#include <bits/stdc++.h>
using namespace std;

const long long MOD = 998244353;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<int> a(n);
        for (int& x : a) scanf("%d", &x);
        sort(a.begin(), a.end());
        long long ans = 1;
        int len = 1;
        for (int i = 1; i < n; i++) {
            if (a[i] == a[i - 1] + 1) {
                len++;
                continue;
            }
            if (len % 2 == 1) ans = ans * ((len + 1) / 2) % MOD;
            len = 1;
        }
        printf("%lld\n", ans);
    }
}
