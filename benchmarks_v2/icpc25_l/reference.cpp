#include <bits/stdc++.h>
using namespace std;

static bool kiayaWins(int n, int x, int y, int a, int b) {
    int gap = y - x - 1;
    // Bằng sức: ai để lại khoảng trống chia hết cho a + 1 thì thắng
    if (a == b) return gap % (a + 1) != 0;
    // Kiaya mạnh hơn: chỉ thua khi bị áp sát và không đủ chỗ lùi quá tầm của Zeros
    if (a > b) return gap > 0 || x - 1 > b;
    // Zeros mạnh hơn: chỉ thua khi bị áp sát ngay và không đủ chỗ lùi quá tầm của Kiaya
    return gap > 0 && gap <= a && n - y <= a;
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, x, y, a, b;
        scanf("%d %d %d %d %d", &n, &x, &y, &a, &b);
        puts(kiayaWins(n, x, y, a, b) ? "Kiaya" : "Zeros");
    }
}
