#include <bits/stdc++.h>
using namespace std;

struct Node {
    int left, right, count;
    long long sum;
};

const int DAYS = 100000;
static Node pool[1800005];
static int root_[DAYS + 2], used = 0;
static vector<pair<int, int>> events[DAYS + 2];

static int insert(int old, int lo, int hi, int pos, int sign, long long power) {
    int v = ++used;
    pool[v] = pool[old];
    pool[v].count += sign;
    pool[v].sum += sign * power;
    if (lo < hi) {
        int mid = (lo + hi) / 2;
        if (pos <= mid) pool[v].left = insert(pool[old].left, lo, mid, pos, sign, power);
        else pool[v].right = insert(pool[old].right, mid + 1, hi, pos, sign, power);
    }
    return v;
}

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return x;
}

int main() {
    int n = readInt(), m = readInt();
    vector<array<int, 3>> monsters(n);
    for (auto& [p, l, r] : monsters) {
        l = readInt();
        r = readInt();
        p = readInt();
    }
    sort(monsters.begin(), monsters.end());
    for (int i = 0; i < n; i++) {
        events[monsters[i][1]].push_back({i, 1});
        events[monsters[i][2] + 1].push_back({i, -1});
    }
    for (int day = 1; day <= DAYS; day++) {
        root_[day] = root_[day - 1];
        for (auto [i, sign] : events[day]) root_[day] = insert(root_[day], 0, n - 1, i, sign, monsters[i][0]);
    }
    long long power = 1;
    while (m--) {
        int t = readInt(), d = readInt(), a = readInt(), f = readInt();
        int need = 1 + (d * power + a) % f;
        int v = root_[t];
        power = 0;
        while (v) {
            if (pool[v].count <= need) {
                power += pool[v].sum;
                break;
            }
            int smaller = pool[pool[v].left].count;
            if (smaller >= need) {
                v = pool[v].left;
            } else {
                need -= smaller;
                power += pool[pool[v].left].sum;
                v = pool[v].right;
            }
        }
        printf("%lld\n", power);
    }
}
