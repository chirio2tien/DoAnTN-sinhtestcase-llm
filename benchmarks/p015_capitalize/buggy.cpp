#include <bits/stdc++.h>
using namespace std;

string capitalize(const string& s) {
    char buf[11];
    strcpy(buf, s.c_str());
    buf[0] = toupper((unsigned char)buf[0]);
    return string(buf);
}

int main() {
    string s;
    if (!(cin >> s)) return 0;
    cout << capitalize(s) << "\n";
    return 0;
}
