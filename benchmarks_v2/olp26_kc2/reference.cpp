#include <bits/stdc++.h>
using namespace std;

// Mỗi lần xuất hiện của một mã nhận một số ngẫu nhiên 64 bit sao cho xor của cả mã bằng 0.
// Đoạn [l, r] trọn bộ khi và chỉ khi (với xác suất sai khoảng 2^-64 mỗi đoạn) hai xor tiền tố bằng nhau.
int main() {
    int n;
    scanf("%d", &n);
    vector<int> a(n), left(n + 1, 0);
    for (int& x : a) {
        scanf("%d", &x);
        left[x]++;
    }
    mt19937_64 rng(20261208);
    vector<unsigned long long> pre(n + 1, 0), open(n + 1, 0);
    for (int i = 0; i < n; i++) {
        int x = a[i];
        unsigned long long w = --left[x] == 0 ? open[x] : rng();
        open[x] ^= w;
        pre[i + 1] = pre[i] ^ w;
    }
    sort(pre.begin(), pre.end());
    long long ans = 0;
    for (int i = 0, j = 0; i <= n; i = j) {
        while (j <= n && pre[j] == pre[i]) j++;
        ans += 1LL * (j - i) * (j - i - 1) / 2;
    }
    printf("%lld\n", ans);
}
