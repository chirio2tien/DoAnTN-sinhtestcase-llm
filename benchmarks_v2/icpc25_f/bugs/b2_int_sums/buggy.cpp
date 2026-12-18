#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        int pre = 0;
        int best = 0;
        int seg = -1000000000;
        int ans = 0;
        for (int i = 0; i < n; i++) {
            int x;
            scanf("%d", &x);
            seg = max(seg, best) + x;
            pre += x;
            best = max(best, pre);
            ans = max({ans, pre, seg});
        }
        printf("%d\n", ans);
    }
}
