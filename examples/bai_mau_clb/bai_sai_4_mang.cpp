// Lỗi bộ nhớ: đọc nhầm giới hạn n ≤ 10^3 nên mảng cố định 1005 phần tử → n lớn ghi tràn mảng (RE).
#include <bits/stdc++.h>
using namespace std;

long long a[1005];

int main() {
    int n;
    scanf("%d", &n);
    for (int i = 0; i < n; i++) scanf("%lld", &a[i]);
    long long best = a[0], cur = 0;
    for (int i = 0; i < n; i++) {
        cur = max(cur + a[i], a[i]);
        best = max(best, cur);
    }
    printf("%lld\n", best);
    return 0;
}
