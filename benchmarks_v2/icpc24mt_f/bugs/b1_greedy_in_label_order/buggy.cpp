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
        int best = 0;
        for (int w = 1; w <= n; w++)
            for (int b = 0; b < 3; b++)
                if ((wish[w] >> b & 1) && room[b] > 0) {
                    room[b]--;
                    best++;
                    break;
                }
        printf("%d\n", best);
    }
}
