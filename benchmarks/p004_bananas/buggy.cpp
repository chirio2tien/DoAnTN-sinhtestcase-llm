#include <iostream>
using namespace std;
int main() {
    long long k, n, w;
    cin >> k >> n >> w;
    long long need = k * w * (w + 1) / 2;
    // Bug: không clamp về 0 khi đủ tiền
    cout << (need - n) << "\n";
    return 0;
}
