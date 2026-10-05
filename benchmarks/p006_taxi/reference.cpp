#include <algorithm>
#include <iostream>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
int main() {
    int n;
    cin >> n;
    int c[5] = {0, 0, 0, 0, 0};
    for (int i = 0; i < n; i++) {
        int s;
        cin >> s;
        c[s]++;
    }
    int ans = c[4] + c[3] + c[2] / 2;
    int ones = max(0, c[1] - c[3]);
    if (c[2] % 2 == 1) {
        ans++;
        ones = max(0, ones - 2);
    }
    ans += (ones + 3) / 4;
    cout << ans << "\n";
    return 0;
}
