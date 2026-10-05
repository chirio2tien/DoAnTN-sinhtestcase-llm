#include <iostream>
#include <vector>
using namespace std;

struct Parity {
    int odd;
    int even;
};

Parity countParity(const vector<int>& a) {
    Parity p{0, 0};
    for (int v : a) {
        if (v % 2 == 1) p.odd++;
        else p.even++;
    }
    return p;
}

bool canPickOddSum(int n, int m, const Parity& p) {
    if (p.odd == 0) {
        return false;
    }
    if (m == n) {
        return p.odd % 2 == 1;
    }
    if (p.even == 0) {
        return p.odd % 2 == 1;
    }
    return true;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n, m;
        cin >> n >> m;
        vector<int> a(n);
        for (int& v : a) cin >> v;
        Parity p = countParity(a);
        cout << (canPickOddSum(n, m, p) ? "Yes" : "No") << "\n";
    }
    return 0;
}
