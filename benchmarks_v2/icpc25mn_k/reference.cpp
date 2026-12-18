#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    int diff = 0;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        diff += i < n / 2 ? x : -x;
    }
    cout << abs(diff) << "\n";
}
