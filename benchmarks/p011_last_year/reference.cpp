#include <iostream>
#include <string>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        string s;
        cin >> n >> s;
        bool ok = false;
        for (int k = 0; k <= 4; k++) {
            if (s.substr(0, k) + s.substr(n - (4 - k)) == "2020") ok = true;
        }
        cout << (ok ? "YES" : "NO") << "\n";
    }
    return 0;
}
