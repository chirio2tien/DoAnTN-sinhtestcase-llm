#include <bits/stdc++.h>
using namespace std;

int main() {
    int m, n, p, q;
    cin >> m >> n >> p >> q;
    bool row = p == 1 || p == m, col = q == 1 || q == n;
    if (row && col) puts("3");
    else if (row || col) puts("5");
    else puts("8");
}
