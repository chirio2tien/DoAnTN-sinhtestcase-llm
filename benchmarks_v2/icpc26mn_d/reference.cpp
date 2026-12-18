#include <bits/stdc++.h>
using namespace std;

static int cnt[26];

int main() {
    string s;
    cin >> s;
    int n = s.size();
    for (char c : s) cnt[c - 'A']++;
    int odd = 0, pairs = 0;
    for (int c : cnt) {
        odd += c % 2;
        pairs += c / 2;
        if (c == n) {
            puts("-1");
            return 0;
        }
    }
    if (odd == 0) printf("%d\n", pairs - 1);
    else if (odd == 1) printf("%d\n", pairs);
    else printf("%d\n", pairs + 1);
}
