#include <iostream>
using namespace std;
int main() {
    int m, n;
    cin >> m >> n;
    // Bug: quên chia 2 — đếm số ô thay vì số domino
    cout << (m * n) << "\n";
    return 0;
}
