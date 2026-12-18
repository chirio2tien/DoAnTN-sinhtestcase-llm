#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    static int a[100000];
    cin >> n;
    for (int i = 1; i <= n; i++) cin >> a[i];
    int diff = 0;
    for (int i = 1; i <= n; i++) diff += i <= n / 2 ? a[i] : -a[i];
    cout << abs(diff) << "\n";
}
