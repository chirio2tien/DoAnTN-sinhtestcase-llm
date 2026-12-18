#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<int> a(n);
    int zeros = 0, sign = 1;
    for (int& x : a) {
        cin >> x;
        if (x == 0) zeros++;
        if (x < 0) sign = -sign;
    }
    sort(a.begin(), a.end());
    if (zeros >= 2) {
        cout << a[n - 1] << " " << a[0] << "\n";
        return 0;
    }
    if (zeros == 1) {
        if (sign > 0) {
            cout << "0 0\n";
            return 0;
        }
        a.erase(find(a.begin(), a.end(), 0));
        cout << a.back() << " " << a[0] << "\n";
        return 0;
    }
    // Không có số 0: bỏ số cùng dấu với tích, trị tuyệt đối nhỏ nhất
    int best = 0;
    for (int x : a)
        if ((x > 0) == (sign > 0) && (best == 0 || abs(x) < abs(best))) best = x;
    if (best == 0) best = a[0];
    cout << best << " " << best << "\n";
}
