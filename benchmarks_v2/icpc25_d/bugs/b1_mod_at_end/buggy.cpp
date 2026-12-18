#include <bits/stdc++.h>
using namespace std;

const unsigned long long MOD = 998244353;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<int> a(n);
        for (int& x : a) scanf("%d", &x);
        sort(a.begin(), a.end());
        unsigned long long ans = 1;
        for (int i = 0, j; i < n; i = j) {
            j = i + 1;
            while (j < n && a[j] == a[j - 1] + 1) j++;
            int len = j - i;
            if (len % 2 == 1) ans *= (len + 1) / 2;
        }
        printf("%llu\n", ans % MOD);
    }
}
