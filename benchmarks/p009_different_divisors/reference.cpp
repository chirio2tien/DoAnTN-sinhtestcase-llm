#include <iostream>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
// Đáp án = p * q với p là số nguyên tố nhỏ nhất >= 1 + d, q nhỏ nhất >= p + d.
bool prime(long long x) {
    if (x < 2) return false;
    for (long long i = 2; i * i <= x; i++)
        if (x % i == 0) return false;
    return true;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        long long d;
        cin >> d;
        long long p = 1 + d;
        while (!prime(p)) p++;
        long long q = p + d;
        while (!prime(q)) q++;
        cout << p * q << "\n";
    }
    return 0;
}
