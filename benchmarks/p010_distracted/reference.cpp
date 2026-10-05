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
        bool used[26] = {false};
        bool ok = true;
        for (int i = 0; i < n; i++) {
            if (i > 0 && s[i] == s[i - 1]) continue;
            if (used[s[i] - 'A']) ok = false;
            used[s[i] - 'A'] = true;
        }
        cout << (ok ? "YES" : "NO") << "\n";
    }
    return 0;
}
