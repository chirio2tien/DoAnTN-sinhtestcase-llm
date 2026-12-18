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
        long long ans = 0, smaller = 0;
        for (int i = 0; i < n;) {
            int j = i;
            while (j < n && a[j] == a[i]) j++;
            long long c = j - i;
            ans += c * (c - 1) / 2 * smaller + c * (c - 1) * (c - 2) / 6;
            smaller += c;
            i = j;
        }
        printf("%lld\n", ans);
    }
}
