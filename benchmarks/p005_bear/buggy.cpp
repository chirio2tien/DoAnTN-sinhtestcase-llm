#include <iostream>
using namespace std;
int main() {
    long long a, b;
    cin >> a >> b;
    int y = 0;
    // Bug: a<b thay vì a<=b — sai khi a==b lúc đầu
    while (a < b) {
        a *= 3;
        b *= 2;
        y++;
    }
    cout << y << "\n";
    return 0;
}
