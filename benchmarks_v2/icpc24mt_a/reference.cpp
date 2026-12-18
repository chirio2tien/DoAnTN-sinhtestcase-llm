#include <bits/stdc++.h>
using namespace std;

int main() {
    const long long NONE = LLONG_MAX;
    int n, capacity, hand;
    cin >> n >> capacity >> hand;
    int top = 1000 * n;
    // bag[v]: khối lượng túi nhỏ nhất để được giá trị v, both[v]: như trên nhưng có thêm một món cầm tay
    vector<long long> bag(top + 1, NONE), both(top + 1, NONE);
    bag[0] = 0;
    for (int i = 0; i < n; i++) {
        int w, c;
        cin >> w >> c;
        for (int v = top; v >= c; v--) {
            if (both[v - c] != NONE) both[v] = min(both[v], both[v - c] + w);
            if (w <= hand) both[v] = min(both[v], bag[v - c]);
            if (bag[v - c] != NONE) bag[v] = min(bag[v], bag[v - c] + w);
        }
    }
    int best = top;
    while (bag[best] > capacity && both[best] > capacity) best--;
    cout << best << "\n";
}
