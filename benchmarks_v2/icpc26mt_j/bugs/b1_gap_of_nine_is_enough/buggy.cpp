#include <bits/stdc++.h>
using namespace std;

static int points[21];

int main() {
    for (int i = 1; i <= 20; i++) {
        string name;
        cin >> name >> points[i];
    }
    int best = -1, second = -1;
    for (int i = 1; i <= 20; i++) {
        if (points[i] > best) {
            second = best;
            best = points[i];
        } else if (points[i] > second) {
            second = points[i];
        }
    }
    puts(best >= second + 9 ? "YES" : "NO");
}
