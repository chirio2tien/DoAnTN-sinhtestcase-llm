// Lỗi biên: best khởi tạo 0 → dãy toàn số âm in 0 thay vì số âm lớn nhất (WA). Qua cả hai ví dụ.
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    long long best = 0, cur = 0;
    for (int i = 0; i < n; i++) {
        long long x;
        scanf("%lld", &x);
        cur = max(cur + x, 0LL);
        best = max(best, cur);
    }
    printf("%lld\n", best);
    return 0;
}
