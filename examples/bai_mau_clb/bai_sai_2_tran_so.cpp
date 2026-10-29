// Tràn số: tổng để kiểu int → sai khi tổng vượt 2^31 - 1 (WA ở test lớn). Qua cả hai ví dụ.
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    int best = INT_MIN, cur = 0;
    for (int i = 0; i < n; i++) {
        int x;
        scanf("%d", &x);
        cur = max(cur + x, x);
        best = max(best, cur);
    }
    printf("%d\n", best);
    return 0;
}
