#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    while (n--) {
        int g, w, r, t;
        cin >> g >> w >> r >> t;
        t %= g + w + r;
        if (t <= g) cout << "Guiding Beat\n";
        else if (t < g + w) cout << "Warning Beat\n";
        else cout << "Resting Phase\n";
    }
}
