#include <bits/stdc++.h>
using namespace std;

static int digits[102];

int main() {
    for (int k = 0; k < 3; k++) {
        string s;
        cin >> s;
        int sign = s[0] == '-' ? -1 : 1;
        if (sign < 0) s = s.substr(1);
        for (size_t i = 0; i < s.size(); i++) digits[i] += sign * (s[s.size() - 1 - i] - '0');
    }
    bool negative = false;
    for (int round = 0; round < 2; round++) {
        for (int i = 0; i < 101; i++) {
            int carry = digits[i] >= 0 ? digits[i] / 10 : -((9 - digits[i]) / 10);
            digits[i] -= carry * 10;
            digits[i + 1] += carry;
        }
        if (digits[101] >= 0) break;
        negative = true;
        for (int& d : digits) d = -d;
    }
    int top = 101;
    while (top >= 0 && digits[top] == 0) top--;
    if (negative) cout << "-";
    for (; top >= 0; top--) cout << digits[top];
    cout << "\n";
}
