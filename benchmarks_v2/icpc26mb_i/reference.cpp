#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;
const int N = 100000;
static long long inverse_[N + 1], expected[N + 1];

int main() {
    inverse_[1] = 1;
    // Lượt i = 1 đổi chỗ ở mỗi kỉ lục mới; lượt i > 1 là chèn vào dãy đã sắp xếp
    for (int i = 2; i <= N; i++) {
        inverse_[i] = (M - M / i) * inverse_[M % i] % M;
        long long pairs = (long long)(i - 1) * (i - 2) / 2;
        expected[i] = (expected[i - 1] + 1 + (pairs + 1) % M * inverse_[i]) % M;
    }
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        printf("%lld\n", expected[n]);
    }
}
