# Security primitives

Passwords use UTF-8 and a fresh 16-byte cryptographic salt. `scrypt-v1`
fixes N=32768, r=8, p=3 and a 32-byte output. The stored format is
`scrypt-v1$hex-salt$hex-digest`. Verification compares digests in constant
time. Budget about 32 MiB per concurrent derivation; limit concurrency
before hashing. Introduce a new format version for future cost changes.

Tokens are signed, not encrypted. Use a random `SECRET` with at least 256
bits of entropy and a positive `MINUTES`. Never log bearer tokens. Decode
pins HS256 and requires a nonblank subject, issue time and expiry. The
subject identifies a username, not its permissions or current account
status. Rotating the secret invalidates all tokens; there is no individual
revocation in this module.

Share one `Limiter` instance across threads. Namespace keys by operation.
Under one lock, a monotonic FIFO expires admissions at age 60 seconds and
updates per-key counts. Denials do not extend the window. Fixed-size SHA-256
key digests and a 100,000-event cap bound retained state. At capacity all
keys are denied until space expires, rather than evicting active limits.
Restarts reset counts and workers do not share them. Use a shared limiter
upstream when deployment-wide enforcement is required.
