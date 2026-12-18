#include <bits/stdc++.h>
using namespace std;

static int n, k;
static vector<int> height_;
static long long total;

static void water(int day) {
    if (day == k) {
        for (int i = 1; i < n; i++)
            if (height_[i] <= height_[i - 1]) return;
        total++;
        return;
    }
    for (int l = 0; l < n; l++) {
        int r = l;
        for (; r < n; r++) {
            height_[r]++;
            water(day + 1);
        }
        for (int i = l; i < n; i++) height_[i]--;
    }
}

int main() {
    cin >> n >> k;
    height_.resize(n);
    for (int& x : height_) cin >> x;
    water(0);
    cout << total % 1000000007 << "\n";
}
