#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, m;
        scanf("%d %d", &n, &m);
        vector<int> a(n + 1), b(m + 1);
        for (int i = 1; i <= n; i++) scanf("%d", &a[i]);
        for (int j = 1; j <= m; j++) scanf("%d", &b[j]);
        int ans = 0;
        for (int i = 1; i <= min(n, m); i++) ans += b[a[i]] == i;
        printf("%d\n", ans);
    }
}
