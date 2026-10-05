#include <iostream>
#include <vector>
using namespace std;

int firstBad(const vector<int>& a, int x) {
    for (int i = 0; i < (int)a.size(); i++) {
        if (a[i] % x != 0) return i;
    }
    return -1;
}

int lastBad(const vector<int>& a, int x) {
    for (int i = (int)a.size() - 1; i >= 0; i--) {
        if (a[i] % x != 0) return i;
    }
    return -1;
}

int longestGood(const vector<int>& a, int x) {
    int n = a.size();
    long long total = 0;
    for (int v : a) total += v;
    if (total % x != 0) {
        return n;
    }
    int l = firstBad(a, x);
    if (l == -1) {
        return -1;
    }
    int r = lastBad(a, x);
    int dropFront = n - 1 - l;
    int dropBack = r + 1;
    return max(dropFront, dropBack);
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n, x;
        cin >> n >> x;
        vector<int> a(n);
        for (int& v : a) cin >> v;
        cout << longestGood(a, x) << "\n";
    }
    return 0;
}
