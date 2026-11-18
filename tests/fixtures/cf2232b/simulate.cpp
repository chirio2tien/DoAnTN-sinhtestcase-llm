#include <bits/stdc++.h>
using namespace std;
// Mô phỏng đúng đề: thử h giảm dần từ max(a), gạt từ trái sang, kiểm tra i vị trí đầu cùng cao h.
bool level(const vector<long long>& a, int len, long long h) {
    long long carry = 0;
    for (int j = 0; j < len; j++) {
        long long cur = a[j] + carry;
        if (cur < h) return false;
        carry = cur - h;
    }
    return true;
}
int main() {
    int t; cin >> t;
    while (t--) {
        int n; cin >> n; vector<long long> a(n);
        for (auto& x : a) cin >> x;
        for (int i = 1; i <= n; i++) {
            long long lo = 0, hi = 2000000000LL;  // lớn nhất h thỏa (đơn điệu: h nhỏ hơn vẫn thỏa)
            while (lo < hi) { long long m = (lo + hi + 1) / 2; if (level(a, i, m)) lo = m; else hi = m - 1; }
            cout << lo << (i == n ? '\n' : ' ');
        }
    }
}
