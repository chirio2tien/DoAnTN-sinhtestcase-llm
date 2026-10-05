#include <iostream>
#include <vector>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
// Phần còn lại phải tăng không ngặt rồi giảm không ngặt: đi từ phải sang trái.
int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<int> a(n);
        for (auto& x : a) cin >> x;
        int pos = n - 1;
        while (pos > 0 && a[pos - 1] >= a[pos]) pos--;
        while (pos > 0 && a[pos - 1] <= a[pos]) pos--;
        cout << pos << "\n";
    }
    return 0;
}
