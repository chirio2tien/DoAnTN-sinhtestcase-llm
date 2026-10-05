#include <bits/stdc++.h>
using namespace std;

int main() {
    string s;
    if (!(cin >> s)) return 0;
    if (!s.empty()) s[0] = toupper((unsigned char)s[0]);
    cout << s << "\n";
    return 0;
}
