#include <bits/stdc++.h>
using namespace std;

typedef unsigned __int128 Set;
const long long M = 1000000007;
const int PRIMES[8] = {2, 3, 5, 7, 11, 13, 17, 19}, LIMIT[8] = {8, 5, 3, 3, 2, 2, 2, 2};
static Set within[8][9];
static vector<pair<long long, Set>> groups[8];
static long long pow2[101];

static int size_(Set s) { return __builtin_popcountll((unsigned long long)s) + __builtin_popcountll((unsigned long long)(s >> 64)); }

static long long factor(long long big, Set s) { return (1 + big * (pow2[size_(s)] - 1)) % M; }

// Chọn số mũ tối đa cho từng số nguyên tố nhỏ, kèm hệ số bao hàm loại trừ
static long long choose(int level, Set allowed) {
    if (level == 8) return 1;
    long long total = 0, power = 1;
    for (int e = 0; e <= LIMIT[level]; e++, power *= PRIMES[level]) {
        long long weight = e < LIMIT[level] ? power - power * PRIMES[level] : power;
        Set left = allowed & within[level][e];
        for (auto& [big, members] : groups[level]) weight = weight % M * factor(big, left & members) % M;
        total = (total + weight % M * choose(level + 1, left)) % M;
    }
    return total;
}

int main() {
    pow2[0] = 1;
    for (int i = 1; i <= 100; i++) pow2[i] = pow2[i - 1] * 2 % M;
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        memset(within, 0, sizeof within);
        for (auto& g : groups) g.clear();
        map<int, pair<int, Set>> byBig;
        for (int i = 0; i < n; i++) {
            int a, last = 0;
            scanf("%d", &a);
            for (int p = 0; p < 8; p++) {
                int e = 0;
                for (; a % PRIMES[p] == 0; a /= PRIMES[p]) e++;
                if (e > 0) last = p;
                for (; e <= LIMIT[p]; e++) within[p][e] |= (Set)1 << i;
            }
            auto& [level, members] = byBig[a];
            level = max(level, last);
            members |= (Set)1 << i;
        }
        for (auto& [big, g] : byBig) groups[g.first].push_back({big, g.second});
        long long answer = choose(0, ~(Set)0) - 1;
        printf("%lld\n", (answer % M + M) % M);
    }
}
