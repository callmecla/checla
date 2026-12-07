"""Try every exchange Checla knows, from THIS computer and network.

Run:  python probe_exchanges.py
Prints which exchanges answer, their BTC price and latency, and the reason
for each failure. Use it to pick exchanges that work where you live.
"""
from checks import prices

m = prices.Monitor()
snap = m.poll("BTC")  # all exchanges
print(f"{'Exchange':<12}{'Result':<8}{'BTC mid':>14}  {'ms':>6}   Note")
for q in snap.quotes:
    if q.ok:
        print(f"{q.exchange:<12}{'OK':<8}{q.mid:>14,.2f}  {q.latency_ms:>6.0f}   {q.quote_ccy}")
    else:
        print(f"{q.exchange:<12}{'FAIL':<8}{'':>14}  {'':>6}   {q.error}")
print("\n" + snap.message)
