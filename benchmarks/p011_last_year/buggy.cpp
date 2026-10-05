#include <iostream>
#include <string>
using namespace std;

const string YEAR = "2020";

bool headMatches(const string& s, int len) {
    for (int i = 0; i < len; i++) {
        if (s[i] != YEAR[i]) return false;
    }
    return true;
}

bool tailMatches(const string& s, int len) {
    int n = s.size();
    for (int i = 0; i < len; i++) {
        if (s[n - len + i] != YEAR[4 - len + i]) return false;
    }
    return true;
}

bool canMakeYear(const string& s) {
    if (s == YEAR) {
        return true;
    }
    for (int head = 0; head < 4; head++) {
        if (headMatches(s, head) && tailMatches(s, 4 - head)) {
            return true;
        }
    }
    return false;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        string s;
        cin >> n >> s;
        cout << (canMakeYear(s) ? "YES" : "NO") << "\n";
    }
    return 0;
}
