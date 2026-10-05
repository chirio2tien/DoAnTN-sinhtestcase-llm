#include <algorithm>
#include <iostream>
#include <vector>
using namespace std;

vector<int> countGroups(int n) {
    vector<int> cnt(5, 0);
    for (int i = 0; i < n; i++) {
        int s;
        cin >> s;
        cnt[s]++;
    }
    return cnt;
}

int carsForOnes(int ones) {
    return (ones + 3) / 4;
}

int minTaxis(const vector<int>& cnt) {
    int taxis = cnt[4];
    int ones = cnt[1];

    taxis += cnt[3];
    ones = max(0, ones - cnt[3]);

    taxis += cnt[2] / 2;
    if (cnt[2] % 2 == 1) {
        taxis++;
        if (ones >= 2) {
            ones -= 2;
        }
    }

    taxis += carsForOnes(ones);
    return taxis;
}

int main() {
    int n;
    cin >> n;
    vector<int> cnt = countGroups(n);
    cout << minTaxis(cnt) << "\n";
    return 0;
}
