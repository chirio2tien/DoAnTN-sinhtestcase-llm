#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, room[3];
        scanf("%d", &n);
        for (int& x : room) scanf("%d", &x);
        vector<int> wish(n + 1);
        for (int b = 0; b < 3; b++) {
            int m;
            scanf("%d", &m);
            while (m--) {
                int w;
                scanf("%d", &w);
                wish[w] |= 1 << b;
            }
        }
        int kinds[8] = {};
        for (int w = 1; w <= n; w++) kinds[wish[w]]++;
        // Lát cắt nhỏ nhất: các tòa trong full tính theo sức chứa, công nhân muốn tòa khác tính từng người
        int best = n;
        for (int full = 0; full < 8; full++) {
            int cut = 0;
            for (int b = 0; b < 3; b++)
                if (full >> b & 1) cut += room[b];
            for (int k = 0; k < 8; k++)
                if (k & ~full) cut += kinds[k];
            best = min(best, cut);
        }
        printf("%d\n", best);
    }
}
