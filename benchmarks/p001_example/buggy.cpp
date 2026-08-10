#include <bits/stdc++.h>
using namespace std;

int main() {
    int w;
    cin >> w;
    // Bug: accepts w=2 (1+1 are not both even positive halves in the intended sense)
    if (w % 2 == 0) cout << "YES\n";
    else cout << "NO\n";
    return 0;
}