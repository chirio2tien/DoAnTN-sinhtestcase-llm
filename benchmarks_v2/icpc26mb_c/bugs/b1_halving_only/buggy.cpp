#include <bits/stdc++.h>
using namespace std;

const int TOP = 200000;
static int cost[TOP + 1], hits[TOP + 1];

int main() {
    int n;
    scanf("%d", &n);
    for (int i = 0; i < n; i++) {
        int x;
        scanf("%d", &x);
        for (int b = x, down = 0;; b /= 2, down++) {
            cost[b] += down;
            hits[b]++;
            if (b == 0) break;
        }
    }
    int best = INT_MAX;
    for (int y = 0; y <= TOP; y++)
        if (hits[y] == n) best = min(best, cost[y]);
    printf("%d\n", best);
}
