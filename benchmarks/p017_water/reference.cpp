#include <bits/stdc++.h>
using namespace std;

int main() {
    long long n, a, b;
    if (!(cin >> n >> a >> b)) return 0;
    long long w = n - a - b;
    if (w == 0) cout << 0 << "\n";
    else cout << n / w << "\n";
    return 0;
}
