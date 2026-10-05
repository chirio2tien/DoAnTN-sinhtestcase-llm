#include <iostream>
#include <vector>
using namespace std;

int climbTail(const vector<int>& a, int pos) {
    while (pos > 0 && a[pos - 1] > a[pos]) {
        pos--;
    }
    return pos;
}

int descendHead(const vector<int>& a, int pos) {
    while (pos > 0 && a[pos - 1] <= a[pos]) {
        pos--;
    }
    return pos;
}

int prefixToErase(const vector<int>& a) {
    int pos = (int)a.size() - 1;
    pos = climbTail(a, pos);
    pos = descendHead(a, pos);
    return pos;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<int> a(n);
        for (int& x : a) cin >> x;
        cout << prefixToErase(a) << "\n";
    }
    return 0;
}
