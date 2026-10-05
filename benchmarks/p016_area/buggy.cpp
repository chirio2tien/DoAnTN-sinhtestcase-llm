#include <bits/stdc++.h>
using namespace std;

long long area(int a, int b) {
    long long s = a * b;
    return s;
}

int main() {
    int a, b;
    if (!(cin >> a >> b)) return 0;
    cout << area(a, b) << "\n";
    return 0;
}
