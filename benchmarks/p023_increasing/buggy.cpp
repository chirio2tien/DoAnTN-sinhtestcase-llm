#include <iostream>
#include <set>
using namespace std;

bool allDistinct(int n) {
    set<int> seen;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        if (seen.count(x)) {
            return false;
        }
        seen.insert(x);
    }
    return true;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        cout << (allDistinct(n) ? "YES" : "NO") << "\n";
    }
    return 0;
}
