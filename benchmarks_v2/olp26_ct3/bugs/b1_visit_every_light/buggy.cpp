#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    ll n, d, g, r, q;
    cin >> n >> d >> g >> r >> q;
    ll period = g + r;
    vector<ll> x(n);
    for (ll& v : x) cin >> v;
    while (q--) {
        ll time, from = 0;
        cin >> time;
        for (ll v : x) {
            time += v - from;
            from = v;
            if (time % period >= g) time += period - time % period;
        }
        cout << time + d - from << " ";
    }
    cout << "\n";
}
