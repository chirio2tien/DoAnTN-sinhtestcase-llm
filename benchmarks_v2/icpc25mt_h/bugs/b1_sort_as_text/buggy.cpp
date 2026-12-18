#include <bits/stdc++.h>
using namespace std;

static int n, t, k, place[12];
static bool used[13];
static vector<array<int, 12>> found;

static void fill_(int pos, int side) {
    if (pos == n) {
        if (side + place[0] == t) {
            array<int, 12> a{};
            copy(place, place + n, a.begin());
            found.push_back(a);
        }
        return;
    }
    for (int x = 1; x <= n; x++) {
        if (used[x] || side + x > t) continue;
        bool corner = pos > 0 && pos % (k - 1) == 0;
        if (corner && side + x != t) continue;
        used[x] = true;
        place[pos] = x;
        fill_(pos + 1, corner ? x : side + x);
        used[x] = false;
    }
}

int main() {
    scanf("%d %d", &n, &t);
    k = n / 3 + 1;
    fill_(0, 0);
    if (found.empty()) {
        puts("-1");
        return 0;
    }
    sort(found.begin(), found.end(), [](const array<int, 12>& a, const array<int, 12>& b) {
        for (int i = 0; i < n; i++)
            if (a[i] != b[i]) return to_string(a[i]) < to_string(b[i]);
        return false;
    });
    for (auto& a : found)
        for (int i = 0; i < n; i++) printf("%d%c", a[i], i + 1 < n ? ' ' : '\n');
    printf("%d\n", (int)found.size());
}
