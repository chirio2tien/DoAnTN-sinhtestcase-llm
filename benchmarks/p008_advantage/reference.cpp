#include <algorithm>
#include <iostream>
#include <vector>
using namespace std;

// Chỉ dùng trong harness chấm oracle accuracy — pipeline sản phẩm không đọc file này.
int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<long long> s(n);
        for (auto& x : s) cin >> x;
        vector<long long> sorted_s = s;
        sort(sorted_s.rbegin(), sorted_s.rend());
        long long first = sorted_s[0], second = sorted_s[1];
        for (int i = 0; i < n; i++) {
            long long other = (s[i] == first) ? second : first;
            cout << s[i] - other << (i + 1 == n ? "\n" : " ");
        }
    }
    return 0;
}
