#include <bits/stdc++.h>
using namespace std;

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return x;
}

int main() {
    int m = readInt(), n = readInt(), k = readInt();
    vector<int> x(k), y(k), start(m + 2);
    for (int i = 0; i < k; i++) {
        x[i] = readInt();
        y[i] = readInt();
        start[x[i] + 1]++;
    }
    for (int i = 1; i <= m + 1; i++) start[i] += start[i - 1];
    vector<int> cells(k), fill(start);
    for (int i = 0; i < k; i++) cells[fill[x[i]]++] = y[i];
    for (int i = 1; i <= m; i++) sort(cells.begin() + start[i], cells.begin() + start[i + 1]);
    string path;
    int col = 0, left = 0;
    for (int i = 1; i <= m; i++) {
        const int* row = cells.data() + start[i];
        int size = start[i + 1] - start[i];
        int need = k / 2 - left - (k - start[i + 1]);
        auto count = [&] {
            int total = 0;
            for (int j = 0; j < size && row[j] <= col; j++) total++;
            return total;
        };
        int taken = count();
        while (taken < need) {
            path += 'R';
            col++;
            taken = count();
        }
        left += taken;
        path += 'D';
    }
    path.append(n - col, 'R');
    puts(path.c_str());
}
