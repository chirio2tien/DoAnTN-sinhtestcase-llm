#include <bits/stdc++.h>
using namespace std;

static int n;
static long long countTree[300001], lengthTree[300001];
static map<int, char> runs;

static void change(int length, int sign) {
    for (int i = length; i <= n; i += i & -i) {
        countTree[i] += sign;
        lengthTree[i] += sign * length;
    }
}

// Cắt để có một đoạn bắt đầu đúng tại p
static map<int, char>::iterator cut(int p) {
    auto after = runs.lower_bound(p);
    if (after->first == p) return after;
    auto before = prev(after);
    change(after->first - before->first, -1);
    change(p - before->first, 1);
    change(after->first - p, 1);
    return runs.insert({p, before->second}).first;
}

int main() {
    int q;
    scanf("%d %d", &n, &q);
    runs[0] = 'A';
    runs[n] = '#';
    change(n, 1);
    while (q--) {
        int type;
        scanf("%d", &type);
        if (type == 2) {
            int k;
            scanf("%d", &k);
            long long few = 0, covered = 0;
            for (int i = k; i > 0; i -= i & -i) {
                few += countTree[i];
                covered += lengthTree[i];
            }
            printf("%lld\n", n - covered - k * ((long long)runs.size() - 1 - few));
            continue;
        }
        int l, r;
        char c;
        scanf("%d %d %c", &l, &r, &c);
        auto right = cut(r + 1), left = cut(l);
        while (left != right) {
            change(next(left)->first - left->first, -1);
            left = runs.erase(left);
        }
        int start = l, end = r + 1;
        if (right->second == c) {
            end = next(right)->first;
            change(end - right->first, -1);
            runs.erase(right);
        }
        auto after = runs.lower_bound(l);
        if (after != runs.begin() && prev(after)->second == c) {
            start = prev(after)->first;
            change(l - start, -1);
            runs.erase(prev(after));
        }
        runs[start] = c;
        change(end - start, 1);
    }
}
