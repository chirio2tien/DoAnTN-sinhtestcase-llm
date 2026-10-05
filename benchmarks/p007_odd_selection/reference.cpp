#include <iostream>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
// Thử mọi số lẻ k phần tử lẻ: cần k <= odd, m - k <= even.
int main() {
    int t;
    cin >> t;
    while (t--) {
        int n, m;
        cin >> n >> m;
        int odd = 0, even = 0;
        for (int i = 0; i < n; i++) {
            int a;
            cin >> a;
            if (a % 2) odd++;
            else even++;
        }
        bool ok = false;
        for (int k = 1; k <= odd && k <= m; k += 2) {
            if (m - k <= even) ok = true;
        }
        cout << (ok ? "Yes" : "No") << "\n";
    }
    return 0;
}
