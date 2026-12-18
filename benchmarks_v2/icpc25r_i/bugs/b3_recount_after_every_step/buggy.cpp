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
            next_permutation(c.begin(), c.end());
            fill(tree, tree + n + 1, 0);
            now = 0;
            for (int i = n - 1; i >= 0; i--) {
                for (int v = c[i] - 1; v > 0; v -= v & -v) now += tree[v];
                for (int v = c[i]; v <= n; v += v & -v) tree[v]++;
            }
            total += now;
        }
        printf("%lld\n", total);
    }
}
