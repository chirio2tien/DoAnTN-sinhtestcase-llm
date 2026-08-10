#include <iostream>
using namespace std;
int main() {
    long long k, n, w;
    cin >> k >> n >> w;
    long long need = k * w * (w + 1) / 2;
    cout << max(0LL, need - n) << "\n";
    return 0;
}
