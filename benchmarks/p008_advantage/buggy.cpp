#include <iostream>
#include <vector>
using namespace std;

bool allEqual(const vector<long long>& s) {
    for (size_t i = 1; i < s.size(); i++) {
        if (s[i] != s[0]) return false;
    }
    return true;
}

void topTwo(const vector<long long>& s, long long& best, long long& second) {
    best = 0;
    second = 0;
    for (long long x : s) {
        if (x > best) {
            second = best;
            best = x;
        } else if (x > second && x < best) {
            second = x;
        }
    }
}

void printLine(const vector<long long>& v) {
    for (size_t i = 0; i < v.size(); i++) {
        cout << v[i] << (i + 1 == v.size() ? "\n" : " ");
    }
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<long long> s(n);
        for (auto& x : s) cin >> x;

        vector<long long> diff(n, 0);
        if (!allEqual(s)) {
            long long best, second;
            topTwo(s, best, second);
            for (int i = 0; i < n; i++) {
                long long other = (s[i] == best) ? second : best;
                diff[i] = s[i] - other;
            }
        }
        printLine(diff);
    }
    return 0;
}
