#include <bits/stdc++.h>
using namespace std;

int main() {
    int m, n, p, q;
    cin >> m >> n >> p >> q;
    int rows = min(m, p + 1) - max(1, p - 1) + 1;
    int cols = min(n, q + 1) - max(1, q - 1) + 1;
    cout << rows * cols - 1 << "\n";
}
