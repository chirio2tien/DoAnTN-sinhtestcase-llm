#include <iostream>
#include <string>
#include <algorithm>
using namespace std;

int lowestPos(const string& s) {
    return min_element(s.begin(), s.end()) - s.begin();
}

bool isValley(const string& s, int p) {
    for (int i = 0; i < p; i++) {
        if (s[i] <= s[i + 1]) return false;
    }
    for (int i = p; i + 1 < (int)s.size(); i++) {
        if (s[i] >= s[i + 1]) return false;
    }
    return true;
}

bool usesFirstLetters(const string& s, int p) {
    if (s[p] != 'a') return false;
    char top = *max_element(s.begin(), s.end());
    return top - 'a' + 1 == (int)s.size();
}

bool isAlphabetical(const string& s) {
    int p = lowestPos(s);
    if (!usesFirstLetters(s, p)) return false;
    return isValley(s, p);
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        string s;
        cin >> s;
        cout << (isAlphabetical(s) ? "YES" : "NO") << "\n";
    }
    return 0;
}
