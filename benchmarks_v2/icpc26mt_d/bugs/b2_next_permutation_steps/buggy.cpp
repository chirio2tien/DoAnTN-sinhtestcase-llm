#include <bits/stdc++.h>
using namespace std;

int main() {
    string path;
    long long k;
    for (char c : string("0123")) {
        int x;
        cin >> x;
        path += string(x, c);
    }
    cin >> k;
    while (--k)
        if (!next_permutation(path.begin(), path.end())) {
            puts("-1");
            return 0;
        }
    for (char& c : path) c = "LRUD"[c - '0'];
    puts(path.c_str());
}
