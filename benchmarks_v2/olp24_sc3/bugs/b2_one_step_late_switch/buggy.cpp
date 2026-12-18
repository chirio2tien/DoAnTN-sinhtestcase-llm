#include <bits/stdc++.h>
using namespace std;

static int line[300005], ring[300005], nextLine[300005], nextRing[300005];

static int find(int* next, int p) {
    while (next[p] != p) {
        next[p] = next[next[p]];
        p = next[p];
    }
    return p;
}

int main() {
    int n, m, q;
    scanf("%d %d %d", &n, &m, &q);
    for (int i = 0; i <= m + 1; i++) nextLine[i] = nextRing[i] = i;
    for (int i = 1; i <= n; i++) {
        int g;
        scanf("%d", &g);
        int p = find(nextLine, g == 1 ? m + 1 : g);
        if (p >= 2) {
            line[p] = i;
            nextLine[p] = p - 1;
        }
        if (i <= m) {
            p = find(nextRing, g);
            ring[p] = i;
            nextRing[p] = p == 1 ? m : p - 1;
        }
    }
    while (q--) {
        int t;
        scanf("%d", &t);
        int x = t <= m + 1 ? line[m + 2 - t] : ring[(m - (t - 1) % m) % m + 1];
        printf("%d ", x ? x : -1);
    }
    puts("");
}
