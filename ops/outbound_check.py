#!/usr/bin/env python3
"""Cuff AI outbound check: a hard gate every email, prospect row and post must pass.

Turns the team's standing rules into a check that fails loudly, so the rules do not
live only as prose in each agent's instructions.

Usage
  python3 outbound_check.py email --mode cold|followup|reply --to ADDR --subject "S" \
      --body-file body.txt [--html-file body.html] [--source-url URL] [--dnc "a.ca,b.com"]
  python3 outbound_check.py prospect --email ADDR --source-url URL [--canada-evidence "text"]
  python3 outbound_check.py post --file draft.txt

Exit code 0 = PASS (warnings allowed), 1 = FAIL. Never send when it fails: fix the text
or skip the recipient, and record the failure reason.
"""
import argparse, html, re, sys
from urllib.parse import urlparse

COMPANY_EMAIL = "info.cuffai@gmail.com"

GENERIC_LOCALS = {
    "info", "hello", "hi", "contact", "contactus", "sales", "office", "admin", "inquiries",
    "inquiry", "enquiries", "enquiry", "questions", "team", "general", "mail", "connect",
    "business", "partners", "partnerships", "solutions", "services", "it", "reception",
    "bonjour", "info.ca", "getintouch", "ask", "talk", "start", "newbusiness",
}
FREE_MAIL = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com",
    "yahoo.com", "yahoo.ca", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com",
    "shaw.ca", "rogers.com", "bell.net", "sympatico.ca", "videotron.ca", "telus.net",
}
BLOCKED_TLDS = (".us", ".gov", ".mil")
BLOCKED_DOMAINS = ("parl.gc.ca", "council.nyc.gov")  # officials: never from outreach tasks

# Always wrong, whatever the context.
BANNED = [
    (r"tamper[\s-]?proof", 'say "tamper-evident", never "tamper-proof"'),
    (r"unhackable|100\s*%\s*secure|bullet[\s-]?proof", "absolute security claim"),
    (r"\$\s?3\s?M\b|\$\s?15\s?M\b|15\s?M post", "old round numbers ($3M / $15M); the round is $750K on a $7M cap"),
    (r"\bwe(?:'ve| have)? (?:helped|protected|secured) \d", "invented traction"),
    (r"\b(?:our|existing) customers\b", "there are no customers yet"),
    (r"(?:antivirus|device management|endpoint (?:security|protection|tools?)|firewalls?)[^.]{0,60}(?:not|n't) (?:built|designed|made) to",
     "outdated claim (Dec 2026): some endpoint products now detect or block AI agents"),
    (r"cuffai\.com|cuff\.ai\b|cufai\.ca", "wrong domain: use cuffai.ca"),
    (r"http://(?:www\.)?cuffai\.ca", "use https:// for cuffai.ca links"),
    (r"\{\{|\}\}|<(?:Company|TAG|GREETING|INTRO|Mon D|name|address)>|\[(?:Name|Company|First name)\]|\bTODO\b|\bXXX\b|lorem ipsum",
     "unfilled placeholder"),
]

# Not built yet: allowed only in a sentence that says so (not / no / yet / without ...).
UNSHIPPED = [
    (r"\bSOC\s?2\b", "SOC 2"),
    (r"\bpen(?:etration)?[\s-]?test", "penetration test"),
    (r"\bSIEM\b", "SIEM export"),
    (r"\blive activity\b|\breal[\s-]?time (?:activity|monitoring)\b", "live activity"),
    (r"\bapproval(?:s| workflow| flow)\b", "approvals"),
    (r"\bmulti[\s-]?(?:tenant|client) (?:view|console|dashboard)\b", "multi-client MSP view"),
    (r"\bintegrat\w*\s+(?:with|into)\s+(?:CrowdStrike|Microsoft Defender|Defender|SentinelOne|Intune|Jamf|ConnectWise|Kaseya|NinjaOne|Datto|Splunk|Sentinel|GitHub)",
     "vendor integration"),
    (r"\b(?:is|are|we're|we are) incorporated\b|\bCuff AI (?:Inc|Ltd|Corp)\b", "incorporation"),
    (r"\bsigned installers?\b|\bnotari[sz]ed\b", "signed installers"),
    (r"\bstolen tokens? (?:used )?elsewhere\b", "detecting stolen tokens used elsewhere"),
]
NEGATION = re.compile(
    r"\b(?:not|no|never|without|yet|isn't|aren't|don't|doesn't|won't|haven't|hasn't|lack|missing|"
    r"coming|planned|roadmap|working on|in development|in progress|later|before|until|instead)\b|n't\b", re.I)

COMPETITORS = r"\b(?:Zenity|Agent 365|Prompt Security|Lakera|Lasso Security|Noma|Aim Security|Pillar Security)\b"
OPT_OUT = re.compile(r'reply\s+["“]?no thanks["”]?', re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def strip_html(s):
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", s)
    return html.unescape(re.sub(r"<[^>]+>", " ", s))


def sentences(text):
    return [p for p in re.split(r"(?<=[.!?])\s+|\n+", text) if p.strip()]


def base_domain(host):
    host = (host or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {
            "on", "qc", "bc", "ab", "mb", "sk", "ns", "nb", "nl", "pe", "nt", "nu", "yk", "gc",
            "co", "com", "org", "net", "ac", "gov"}:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def check_text(text, fails, warns, allowed_emails, post=False):
    for pat, why in BANNED:
        m = re.search(pat, text, re.I)
        if m:
            fails.append(f'banned: "{m.group(0)}" ({why})')
    prev = ""
    for s in sentences(text):
        ctx = (prev + " " + s) if prev.rstrip().endswith("?") else s   # a question heading answers for its sentence
        prev = s
        for pat, name in UNSHIPPED:
            m = re.search(pat, s, re.I)
            if m and not NEGATION.search(ctx):
                fails.append(f'unshipped feature claimed: {name} in "{s.strip()[:120]}" '
                             '(only mention it as not built yet)')
    for e in set(EMAIL_RE.findall(text)):
        if e.lower() not in allowed_emails:
            fails.append(f"unexpected email address in text: {e} (only {COMPANY_EMAIL} may appear)")
    m = re.search(COMPETITORS, text)
    if m:
        (fails if post else warns).append(f'competitor named: "{m.group(0)}"')


def check_address(addr, mode, fails, warns, source_url=None, dnc=()):
    addr = addr.strip()
    if not re.fullmatch(EMAIL_RE.pattern, addr):
        fails.append(f"not a single valid address: {addr!r}")
        return
    local, dom = addr.lower().split("@", 1)
    if dom.endswith(BLOCKED_TLDS) or any(dom == d or dom.endswith("." + d) for d in BLOCKED_DOMAINS):
        fails.append(f"recipient domain not allowed for outreach: {dom} (US/government/officials)")
    if base_domain(dom) in {base_domain(d) for d in dnc if d.strip()}:
        fails.append(f"recipient is on the do-not-contact list: {dom}")
    if mode in ("cold", "prospect"):
        if dom in FREE_MAIL:
            fails.append(f"free/personal mailbox domain: {dom}")
        if local.split("+")[0] not in GENERIC_LOCALS:
            fails.append(f'"{local}@" looks like a named person or non-general inbox; use a general address '
                         "(info@, hello@, contact@, sales@ ...) published on the company's own site")
        if not source_url:
            fails.append("--source-url (the company's own page where the address is published) is required")
        else:
            host = urlparse(source_url if "://" in source_url else "https://" + source_url).hostname
            if base_domain(host) != base_domain(dom):
                fails.append(f"address domain {dom} does not match the source page domain {host}")
        if not dom.endswith(".ca"):
            warns.append(f"{dom} is not .ca: confirm the organisation is Canadian (CASL; no US outreach)")


def run_email(a):
    fails, warns = [], []
    if a.sender.lower() != COMPANY_EMAIL:
        fails.append(f"sender must be {COMPANY_EMAIL}")
    check_address(a.to, a.mode, fails, warns, a.source_url, (a.dnc or "").split(","))
    body = open(a.body_file, encoding="utf-8").read()
    parts = [a.subject or "", body]
    if a.html_file:
        parts.append(strip_html(open(a.html_file, encoding="utf-8").read()))
    text = "\n".join(parts)
    check_text(text, fails, warns, {COMPANY_EMAIL, a.to.strip().lower()})
    if not (a.subject or "").strip() and a.mode == "cold":
        fails.append("empty subject")
    if a.mode in ("cold", "followup"):
        for i, p in enumerate(parts[1:], 1):
            if not OPT_OUT.search(p):
                fails.append(('plain' if i == 1 else 'HTML') + ' body is missing the opt-out line: '
                             'Not interested? Reply "no thanks" and I won\'t email again.')
    if "Andrew Sterling" not in body or "cuffai.ca" not in body:
        fails.append("signature missing (Andrew Sterling / Founder, Cuff AI / info.cuffai@gmail.com / https://cuffai.ca)")
    words = len(body.split())
    limit = {"cold": 330, "followup": 120, "reply": 220}[a.mode]
    if words > limit:
        warns.append(f"plain body is {words} words (aim for under {limit})")
    return fails, warns


def run_prospect(a):
    fails, warns = [], []
    check_address(a.email, "prospect", fails, warns, a.source_url, (a.dnc or "").split(","))
    dom = a.email.lower().rsplit("@", 1)[-1]
    if not dom.endswith(".ca") and not (a.canada_evidence or "").strip():
        fails.append("non-.ca domain needs --canada-evidence (e.g. 'Head office: Toronto, ON' from their site)")
    return fails, warns


def run_post(a):
    fails, warns = [], []
    text = open(a.file, encoding="utf-8").read()
    check_text(text, fails, warns, {COMPANY_EMAIL}, post=True)
    if re.search(r"\b(?:only \d+ (?:spots|seats) left|last chance|act now|expires (?:today|tonight))\b", text, re.I):
        fails.append("fake urgency or scarcity")
    return fails, warns


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("email")
    e.add_argument("--mode", choices=["cold", "followup", "reply"], required=True)
    e.add_argument("--to", required=True)
    e.add_argument("--from", dest="sender", default=COMPANY_EMAIL)
    e.add_argument("--subject", default="")
    e.add_argument("--body-file", required=True)
    e.add_argument("--html-file")
    e.add_argument("--source-url")
    e.add_argument("--dnc", help="comma-separated domains that said no thanks / passed")
    r = sub.add_parser("prospect")
    r.add_argument("--email", required=True)
    r.add_argument("--source-url", required=True)
    r.add_argument("--canada-evidence")
    r.add_argument("--dnc")
    o = sub.add_parser("post")
    o.add_argument("--file", required=True)
    a = p.parse_args()
    fails, warns = {"email": run_email, "prospect": run_prospect, "post": run_post}[a.cmd](a)
    for w in warns:
        print("WARN:", w)
    for f in fails:
        print("FAIL:", f)
    print("RESULT:", "FAIL" if fails else "PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
