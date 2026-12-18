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
        int before = -1;
        for (int b = x, down = 0;; before = b, b /= 2, down++) {
            cost[b] += down;
            hits[b]++;
            // Nếu vừa đi từ 2b + 1 xuống b thì nhánh 2b + 1, 4b + 3, ... đã được tính rẻ hơn
            if (before != 2 * b + 1)
                for (int y = 2 * b + 1, up = 1; y <= TOP; y = 2 * y + 1, up++) {
                    cost[y] += down + up;
                    hits[y]++;
                }
            if (b == 0) break;
        }
    }
    int best = INT_MAX;
    for (int y = 0; y <= TOP; y++)
        if (hits[y] == n) best = min(best, cost[y]);
    printf("%d\n", best);
}
