#include <iostream>
using namespace std;
int main() {
    long long x;
    cin >> x;
    // Bug: thiếu làm tròn lên — x=1..4 → 0 thay vì 1
    cout << (x / 5) << "\n";
    return 0;
}
