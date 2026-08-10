#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<long long> a(n);
    for (int i = 0; i < n; i++) scanf("%lld", &a[i]);

    long long sum = 0;
    // BUG (cấy sẵn): off-by-one, bỏ sót phần tử cuối cùng
    for (int i = 0; i < n - 1; i++) sum += a[i];

    printf("%lld\n", sum);
    return 0;
}