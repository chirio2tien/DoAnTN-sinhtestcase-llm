#include <bits/stdc++.h>
using namespace std;

static char z[2000001];

static bool dropOne(const char* u, const char* s, int h) {
    int i = 0;
    for (int j = 0; j <= h; j++)
        if (i < h && u[j] == s[i]) i++;
    return i == h;
}

int main() {
    int n;
    if (scanf("%d %s", &n, z) != 2) return 0;
    if (n % 2 == 0) {
        puts("No Solution");
        return 0;
    }
    int h = n / 2;
    bool okA = dropOne(z, z + h + 1, h);
    bool okB = dropOne(z + h, z, h);
    bool same = memcmp(z, z + h + 1, h) == 0;
    if (okA && okB && !same) puts("Multiple Solutions");
    else if (okA) printf("%.*s\n", h, z + h + 1);
    else if (okB) printf("%.*s\n", h, z);
    else puts("No Solution");
}
