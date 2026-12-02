"""Module 1: Network integrity check.

Compares system DNS answers against DNS-over-HTTPS (DoH) answers and
validates the TLS certificate of a set of finance domains.
Plain sockets/ssl/HTTPS only, so it runs the same on Android and iOS.

Three different things can go wrong, and they mean different things:
  - certificate not trusted: the server (or something in between) presented
    a certificate that doesn't chain to a trusted root. This is what
    interception and many block pages look like. Rated "bad".
  - couldn't connect: reset, timeout, refused, no DNS answer. Often just a
    site blocked or down on this network. Rated "warn".
  - DNS disagreement: the system resolver and Cloudflare's DoH gave
    different IPs. Often normal (CDNs), so only "warn" on its own.
"""
from __future__ import annotations

import socket
import ssl
from dataclasses import dataclass, field

import certifi
import httpx

DOMAINS = [
    "www.paypal.com",
    "www.gcash.com",
    "www.bdo.com.ph",
    "www.bpi.com.ph",
    "www.binance.com",
    "www.coinbase.com",
]

DOH_URL = "https://cloudflare-dns.com/dns-query"


@dataclass
class DomainResult:
    domain: str
    system_ips: set[str] = field(default_factory=set)
    doh_ips: set[str] = field(default_factory=set)
    issuer: str = ""  # only set when the certificate validated
    tls_ok: bool = False
    tls_failure: str = ""  # "" | "cert" | "tls" | "connect"
    tls_error: str = ""
    notes: list[str] = field(default_factory=list)
    level: str = "ok"  # ok | warn | bad


def system_resolve(domain: str) -> set[str]:
    try:
        infos = socket.getaddrinfo(domain, 443, socket.AF_INET, socket.SOCK_STREAM)
        return {i[4][0] for i in infos}
    except OSError:
        return set()


def doh_resolve(domain: str) -> set[str]:
    try:
        r = httpx.get(
            DOH_URL,
            params={"name": domain, "type": "A"},
            headers={"accept": "application/dns-json"},
            timeout=6,
        )
        r.raise_for_status()
        return {a["data"] for a in r.json().get("Answer", []) if a.get("type") == 1}
    except Exception:
        return set()


def tls_issuer(domain: str, port: int = 443) -> tuple[bool, str, str]:
    """Validate the certificate chain. Returns (ok, issuer_or_error, kind).

    kind is "" on success, else "cert" (chain not trusted), "tls" (other TLS
    failure) or "connect" (couldn't reach the server at all).

    Uses the certifi (Mozilla) CA bundle explicitly rather than the OS store:
    Python on Android has no OS trust store configured, which would make every
    site look untrusted. A side effect worth having for this app: a MITM using
    a locally installed root certificate is flagged instead of trusted.
    """
    ctx = ssl.create_default_context(cafile=certifi.where())
    try:
        with socket.create_connection((domain, port), timeout=6) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as tls:
                cert = tls.getpeercert()
        issuer = dict(x[0] for x in cert.get("issuer", ()))
        return True, issuer.get("organizationName") or issuer.get("commonName", "unknown"), ""
    except ssl.SSLCertVerificationError as e:
        # verify_message is the human reason, e.g. "self-signed certificate",
        # "unable to get local issuer certificate", "Hostname mismatch".
        return False, e.verify_message or str(e), "cert"
    except ssl.SSLError as e:
        return False, str(e.reason or e), "tls"
    except OSError as e:
        return False, str(e), "connect"


def _ips(s: set[str]) -> str:
    return ", ".join(sorted(s)[:3])


def check_domain(domain: str) -> DomainResult:
    res = DomainResult(domain=domain)
    res.system_ips = system_resolve(domain)
    res.doh_ips = doh_resolve(domain)
    res.tls_ok, detail, res.tls_failure = tls_issuer(domain)
    if res.tls_ok:
        res.issuer = detail
    else:
        res.tls_error = detail

    dns_differs = bool(res.system_ips and res.doh_ips and not (res.system_ips & res.doh_ips))

    if res.tls_failure in ("cert", "tls"):
        res.level = "bad"
        if dns_differs:
            res.notes.append(
                f"Certificate not trusted ({detail}), and your DNS sent you to a different server "
                "than Cloudflare's did. You are probably being redirected. Don't log in on this network."
            )
        else:
            res.notes.append(
                f"Certificate not trusted ({detail}). This is what interception or a block page "
                "looks like. Don't log in on this network."
            )
    elif res.tls_failure == "connect":
        res.level = "warn"
        res.notes.append(f"Couldn't connect ({detail}). It may be blocked or down on this network.")

    if not res.system_ips:
        res.notes.append("System DNS returned no answer for this site.")
        if res.level == "ok":
            res.level = "warn"

    if dns_differs:
        res.notes.append(
            f"DNS differs. System: {_ips(res.system_ips)}  |  Cloudflare: {_ips(res.doh_ips)}"
            + ("" if res.tls_failure in ("cert", "tls") else " (often normal for CDNs)")
        )
        if res.level == "ok":
            res.level = "warn"
    return res


def run_all(domains: list[str] | None = None) -> list[DomainResult]:
    results = [check_domain(d) for d in (domains or DOMAINS)]
    # If DoH failed for only some domains, say so per row. If it failed for
    # all of them, that's one network-level fact, reported once by summary_notes.
    if any(r.doh_ips for r in results):
        for r in results:
            if not r.doh_ips:
                r.notes.append("Cloudflare DNS lookup failed for this site, so DNS wasn't cross-checked.")
    return results


def summary_notes(results: list[DomainResult]) -> list[str]:
    notes = []
    if results and not any(r.doh_ips for r in results):
        notes.append(
            "DNS-over-HTTPS (Cloudflare) didn't answer for any site, so DNS answers weren't "
            "cross-checked. Some networks block it."
        )
    return notes


def overall_verdict(results: list[DomainResult]) -> tuple[str, str]:
    bad = [r for r in results if r.level == "bad"]
    unreachable = [r for r in results if r.tls_failure == "connect"]
    dns_warn = [r for r in results if r.level == "warn" and not r.tls_failure]
    if bad:
        return "bad", (
            f"Don't log in here. {len(bad)} site(s) showed a certificate this device doesn't trust."
        )
    if unreachable:
        return "warn", (
            f"{len(unreachable)} site(s) couldn't be reached. They may be blocked on this network."
        )
    if len(dns_warn) >= 2:
        return "warn", "Suspicious. Several sites resolve differently than expected."
    return "ok", "Looks fine. Certificates validated and DNS is consistent."
