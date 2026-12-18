#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<int> c(n), a(n), seen(n + 1, -1);
        for (int& x : c) scanf("%d", &x);
        for (int& x : a) scanf("%d", &x);
        long long answer = LLONG_MIN;
        for (int r = 0; r < n; r++) {
            long long sum = 0;
            for (int l = r; l >= 0; l--) {
                if (seen[c[l]] != r) sum += a[l];
                seen[c[l]] = r;
                answer = max(answer, sum);
            }
        }
        printf("%lld\n", answer);
    }
}
