#include <iostream>
using namespace std;

bool isPrime(long long x) {
    if (x < 2) return false;
    for (long long i = 2; i * i < x; i++) {
        if (x % i == 0) return false;
    }
    return true;
}

long long nextPrime(long long from) {
    while (!isPrime(from)) {
        from++;
    }
    return from;
}

long long smallestAnswer(long long d) {
    long long p = nextPrime(1 + d);
    long long q = nextPrime(p + d);
    return p * q;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        long long d;
        cin >> d;
        cout << smallestAnswer(d) << "\n";
    }
    return 0;
}
