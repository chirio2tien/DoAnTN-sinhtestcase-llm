#include <bits/stdc++.h>
using namespace std;

long long perWater(long long n, long long a, long long b) {
    long long w = n - a - b;
    return n / w;
}

int main() {
    long long n, a, b;
    if (!(cin >> n >> a >> b)) return 0;
    cout << perWater(n, a, b) << "\n";
    return 0;
}
