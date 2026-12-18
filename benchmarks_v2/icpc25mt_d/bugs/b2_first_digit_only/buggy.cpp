#include <bits/stdc++.h>
using namespace std;

static string words[21];

int main() {
    istringstream list_(
        "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
        "eighteen nineteen twenty");
    for (int i = 1; i <= 20; i++) list_ >> words[i];
    string s;
    cin >> s;
    if (isdigit(s[0])) {
        cout << words[s[0] - '0'] << "\n";
        return 0;
    }
    int best = 0, fewest = 2;
    for (int i = 1; i <= 20; i++) {
        if (words[i].size() != s.size()) continue;
        int wrong = 0;
        for (size_t j = 0; j < s.size(); j++) wrong += s[j] != words[i][j];
        if (wrong < fewest) {
            fewest = wrong;
            best = i;
        }
    }
    cout << best << "\n";
}
