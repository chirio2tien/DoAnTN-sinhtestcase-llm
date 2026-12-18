#include <bits/stdc++.h>
using namespace std;

static int phase[3000];

int main() {
    int n;
    cin >> n;
    while (n--) {
        int g, w, r, t;
        cin >> g >> w >> r >> t;
        for (int i = 0; i <= t; i++) {
            int x = i % (g + w + r);
            phase[i] = x < g ? 0 : x < g + w ? 1 : 2;
        }
        if (phase[t] == 0) cout << "Guiding Beat\n";
        else if (phase[t] == 1) cout << "Warning Beat\n";
        else cout << "Resting Phase\n";
    }
}
