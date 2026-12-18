#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<int> a(n);
        for (int& x : a) scanf("%d", &x);
        sort(a.begin(), a.end());
        long long ans = 0;
        for (int i = 0; i < n; i++)
            for (int j = i - 1; j >= 0 && a[j] == a[i]; j--) ans += j;
        printf("%lld\n", ans);
    }
}
