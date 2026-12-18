#include <bits/stdc++.h>
using namespace std;

static int tree[200001];

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, k;
        scanf("%d %d", &n, &k);
        vector<int> c(n);
        for (int& x : c) scanf("%d", &x);
        fill(tree, tree + n + 1, 0);
        long long now = 0;
        for (int i = n - 1; i >= 0; i--) {
            for (int v = c[i] - 1; v > 0; v -= v & -v) now += tree[v];
            for (int v = c[i]; v <= n; v += v & -v) tree[v]++;
        }
        long long total = now;
        while (k--) {
            // Đoạn cuối không tăng dài nhất; inside là số nghịch thế nằm trong đoạn đó
            int i = n - 2, same = 1;
            long long inside = 0;
            for (; c[i] >= c[i + 1]; i--) {
                same = c[i] == c[i + 1] ? same + 1 : 1;
                inside += n - i - same;
            }
            int j = n - 1, smaller = 0;
            for (; c[j] <= c[i]; j--) smaller += c[j] < c[i];
            now += n - j - smaller - inside;
            swap(c[i], c[j]);
            reverse(c.begin() + i + 1, c.end());
            total += now;
        }
        printf("%lld\n", total);
    }
}
