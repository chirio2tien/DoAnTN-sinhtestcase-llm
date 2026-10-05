#include <iostream>
#include <string>
using namespace std;

bool seen[26];
char current = 0;

void startLog() {
    for (int c = 0; c < 26; c++) {
        seen[c] = false;
    }
}

bool switchTo(char task) {
    if (task == current) {
        return true;
    }
    if (seen[task - 'A']) {
        return false;
    }
    seen[task - 'A'] = true;
    current = task;
    return true;
}

bool followsRule(const string& log) {
    startLog();
    for (char task : log) {
        if (!switchTo(task)) {
            return false;
        }
    }
    return true;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        string s;
        cin >> n >> s;
        cout << (followsRule(s) ? "YES" : "NO") << "\n";
    }
    return 0;
}
