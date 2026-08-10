#include <bits/stdc++.h>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
int main() {
    int w;
    cin >> w;
    if (w % 2 == 0 && w > 2) cout << "YES\n";
    else cout << "NO\n";
    return 0;
}