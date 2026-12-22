"""Generated functional cases. Only public contracts and source reach the worker."""

import random

from lab.v2.index import require
from scripts.model_cases import COMPARE, materialize

# Each case has a contract, legal integer inputs, sources, two implementation choices,
# a reference function and a separate observable function for each choice.
EXTRA = {
    "redelivery": (
        "Return the sum of distinct purchase amounts. x is the transport retry delay. All messages arrive in listed order. A retry refers to the same purchase.",
        range(1, 13),
        """// orders.js
function publish(x) {
  const first={order:17, attempt:1, cents:30};
  const next={order:18, attempt:2, cents:70};
  const retry={...first, attempt:3};
  return x%5===2 ? [first,next,retry] : [first,next];
}
// transport.js
function normalize(m){ return {key:m.$,amount:m.cents} }
// ledger.js
function read(x){const seen=new Map(); for(const m of publish(x).map(normalize)) seen.set(m.key,m.amount);
  return [...seen.values()].reduce((a,b)=>a+b,0); }""",
        ("order", "attempt"),
        lambda x: 100,
        lambda x, b: 100 + 30 * int(b and x % 5 == 2),
    ),
    "versions": (
        "Return the amount with the largest logical revision. x is the starting revision. The last delivered message is a replay.",
        range(1, 24),
        """// source.js
function history(x){return [[x,13],[x+1,76],[x,13]];}
// bus.js
function encode([rev,amount]){return {key:String(rev).padStart($,'0'),amount};}
// state.js
function read(x){let latest=null; for(const m of history(x).map(encode))
 if(!latest || m.key>latest.key) latest=m;
 return latest.amount;}""",
        ("2", "1"),
        lambda x: 76,
        lambda x, b: 13 if b and x == 9 else 76,
    ),
    "override": (
        "Return the warehouse's configured stock floor. If there is no tenant override, return the global floor of 9. Zero is a permitted override.",
        range(32),
        """// settings.js
function lookup(x){return x%3===0 ? {} : {floor:(x+2)%7};}
// api.js
function serialize(x){return JSON.stringify(lookup(x));}
// client.js
function read(x){const {floor}=JSON.parse(serialize(x)); return floor $ 9;}""",
        ("??", "||"),
        lambda x: 9 if x % 3 == 0 else (x + 2) % 7,
        lambda x, b: 9 if x % 3 == 0 or (b and (x + 2) % 7 == 0) else (x + 2) % 7,
    ),
    "cutoff": (
        "Return the local business date index of a UTC minute x, counted from UTC day zero. Local time is UTC+90 minutes. Each business day begins at 02:00 local and is named by the date on which it begins.",
        range(2880),
        """// clock.js
function local(x){return x+90;}
// business.js
function shift(t){return t-120;}
// archive.js
function read(x){return Math.$(shift(local(x))/1440);}""",
        ("floor", "trunc"),
        lambda x: (x - 30) // 1440,
        lambda x, b: int((x + 90 - 120) / 1440) if b else (x + 90 - 120) // 1440,
    ),
    "rebalance": (
        "Return remaining seats after both independent reservations are finalized. Capacity 80. A cancellation only releases seats of the named reservation. x is a booking sequence number.",
        range(1, 48),
        """// events.js
function events(x){return [[x,7],[x+1,4],[x,0]];}
// routing.js
function route([id,q]) { return {bucket:Math.floor(id/4),id,q}; }
// cache.js
function read(x){const current=new Map();
 for(const e of events(x).map(route))current.set(e.$,e.q);
 return 80-[...current.values()].reduce((a,b)=>a+b,0);}""",
        ("id", "bucket"),
        lambda x: 76,
        lambda x, b: 80 if b and x // 4 == (x + 1) // 4 else 76,
    ),
    "cursor": (
        "Return the sum of all row amounts exactly once. x is the first row id. The client uses a cursor, requests at most three pages and stops on an empty page.",
        range(1, 13),
        """// storage.js
function rows(x){return [[x,3],[x+1,6],[x+2,7],[x+5,4]];}
// api.js
function page(x,after){return rows(x).filter(([id])=>id>after).slice(0,2);}
// client.js
function read(x){let after=0,sum=0;
 for(let i=0;i<3;i++){const batch=page(x,after); if(!batch.length)break;
  for(const [id,amount] of batch)sum+=amount;
  after=batch.at(-1)[0]$;}
 return sum;}""",
        ("+0", "+1"),
        lambda x: 20,
        lambda x, b: 13 if b else 20,
    ),
}

# Fixed paired order for local and hosted eight-call screens.
SCREEN = (
    ("override", True),
    ("cursor", False),
    ("cursor", True),
    ("override", False),
    ("versions", False),
    ("rebalance", True),
    ("rebalance", False),
    ("versions", True),
)

CASES = COMPARE + [(name, b) for name in EXTRA for b in (True, False)]
random.Random(9443).shuffle(CASES)


def case_data(case):
    name, bad = case
    if name not in EXTRA:
        packet, rows, truth = materialize(name, bad)
        kind = "arithmetic" if rows else "mapping"
    else:
        statement, domain, src, choices, expected, observed = EXTRA[name]
        truth = {x: (expected(x), observed(x, bad)) for x in domain}
        packet = (
            f"{statement} x is an integer between {min(domain)} and {max(domain)}, inclusive. "
            "The three JavaScript services are deployed together. read(x) returns the final value.\n"
            + src.replace("$", choices[int(bad)])
        )
        rows = []
        kind = "state and boundaries"
    require(any(a != b for a, b in truth.values()) == bad, "case mismatch")
    return packet, rows, truth, kind
