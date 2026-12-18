#include <bits/stdc++.h>
using namespace std;

const long long MOD = 998244353;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<int> a(200005);
        for (int i = 0; i < n; i++) scanf("%d", &a[i]);
        sort(a.begin(), a.begin() + n);
        long long ans = 1;
        for (int i = 0, j; i < n; i = j) {
            j = i + 1;
            while (j < n && a[j] == a[j - 1] + 1) j++;
            int len = j - i;
            if (len % 2 == 1) ans = ans * ((len + 1) / 2) % MOD;
        }
        printf("%lld\n", ans);
    }
}
