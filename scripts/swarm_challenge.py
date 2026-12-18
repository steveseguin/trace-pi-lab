"""Separate difficulty extension for the Luna and Terra profiles. No profile reselection."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

from lab.v2.index import digest, require
from scripts.model_cases import grade
from scripts.swarm_models import OUT, evaluate

EXAMPLES = {
    "proration": (
        199,
        "Return the fee in cents on gross cents x. Apply 17 percent once to the whole and round half up. Batching may split the transfer.",
        """// billing.js
function split(x){const a=Math.floor(x*3/5);return [a,x-a];}
// accounting.js
function quote(n){return [Math.floor(17*n/100),17*n%100];}
// reconciliation.js
function read(x){
 const [[a,b],[c,d]]=split(x).map(quote);
 const r=b+d;
 const carry=Math.floor(r/100);
 const rest=r%100;
 const extra=x%7===3 ? Number(rest $ 50) : Math.floor((rest+50)/100);
 return a+c+carry+extra;
}""",
        (">=", ">"),
        lambda x: (17 * x + 50) // 100,
        lambda x, b: (17 * x + (49 if b and x % 7 == 3 else 50)) // 100,
    ),
    "rollover": (
        510,
        "The most recent logical revision wins. x is the initial logical revision. Records are delivered in the listed order, including a replay. Wire counters are unsigned bytes. All revisions in a batch are within 4 increments.",
        """// orders.js
function stream(x){return [[x,20],[x+3,80],[x+1,55]];}
// bus.js
function pack([n,v]){return {rev:n%256,v};}
// views.js
function read(x){
 let head=null;
 for(const row of stream(x).map(pack)){
   if(row.rev $)continue;
   const distance=head===null ? 1 : (256+row.rev-head.rev)%256;
   if(distance>0&&distance<128)head=row;
 }
 return head.v;
}""",
        ("== null", "=== 0"),
        lambda x: 80,
        lambda x, b: 55 if b and (x + 3) % 256 == 0 else 80,
    ),
    "eviction": (
        239,
        "A purchase id contributes only once, even on redelivery. Return total cents. x is the day's routing seed. Other ids are distinct purchases regardless of price.",
        """// checkout.js
function events(x) {
 const rows=[[1,12],[2,19],[3,7],[4,8]];
 if(x%9===4) rows.push(rows[0]);
 return rows;
}
// broker.js
function shards(x){return (x%11===8)?1:2;}
// summary.js
function read(x){
 let sum=0;
 const seen=[[],[]];
 for(const [id,amount] of events(x)){
   const fifo=seen[id%shards(x)];
   if(fifo.includes(id))continue;
   sum+=amount;
   fifo.push(id);
   if(fifo.length>$)fifo.shift();
 }
 return sum;
}""",
        ("4", "3"),
        lambda x: 46,
        lambda x, b: 58 if b and x % 9 == 4 and x % 11 == 8 else 46,
    ),
    "calendar": (
        239,
        "Count the number of covered days in a 31 day cycle after union of the two inclusive intervals. Days are zero based. x is a planning seed. Wrap across the end of the cycle.",
        """// plans.js
function periods(x){const s=x%31;return [[s,4],[(s+3)%31,5]];}
// platform.js
function flatten([d,n]){
 if(d+n<=31)return [[d,d+n-1]];
 return [[d,30],[0,d+n-32]];
}
// calendar.js
function read(x){
 const days=new Set();
 for(const [a,b] of periods(x).flatMap(flatten)){
   if(a===b && x%5===1) $;
   for(let k=a;k<=b;k++)days.add(k);
 }
 return days.size;
}""",
        ("days.add(a)", "continue"),
        lambda x: 8,
        lambda x, b: len(
            {
                k
                for d, n in [(x % 31, 4), ((x + 3) % 31, 5)]
                for lo, hi in (
                    [(d, d + n - 1)] if d + n <= 31 else [(d, 30), (0, d + n - 32)]
                )
                if not (b and lo == hi and x % 5 == 1)
                for k in range(lo, hi + 1)
            }
        ),
    ),
}
NAMES = ("5.6-luna", "6-luna", "6.1-terra")
ORDER = [
    ("calendar", False),
    ("proration", True),
    ("rollover", True),
    ("eviction", False),
    ("calendar", True),
    ("proration", False),
    ("eviction", True),
    ("rollover", False),
]


def challenge(case):
    name, bad = case
    upper, rule, src, choices, expected, actual = EXAMPLES[name]
    truth = {x: (expected(x), actual(x, bad)) for x in range(1, upper + 1)}
    require(any(a != b for a, b in truth.values()) == bad, "bad grade key")
    text = (
        f"{rule} Use integer x in [1,{upper}]. All services are deployed together. JavaScript read(x) is the final result.\n"
        + src.replace("$", choices[int(bad)])
    )
    return text, [], truth, "difficulty extension"


def validate():
    # Run only the fixed lab-authored JavaScript strings above, never a reviewed checkout.
    for case in ORDER:
        text, _, truth, _ = challenge(case)
        js = (
            text.split("\n", 1)[1]
            + "\nconsole.log(JSON.stringify("
            + json.dumps(list(truth))
            + ".map(read)))"
        )
        values = json.loads(
            subprocess.check_output(["/usr/bin/node", "-e", js], timeout=3)
        )
        require(values == [t[1] for t in truth.values()], "oracle disagreement")


def plan():
    return {
        "profiles": {
            n: json.loads((OUT / n / "selection.json").read_text())["chosen"]
            for n in NAMES
        },
        "order": [digest(challenge(case)) for case in ORDER],
        "scope": "Follow-up after viewing primary results. No pooled acceptance scores.",
    }


def run(name):
    folder = OUT / "extension" / name
    folder.mkdir(exist_ok=False)
    profile = plan()["profiles"][name]
    for i, c in enumerate(ORDER):
        row = evaluate(name, c, profile, materialize=challenge)
        require(
            row["outcome"] == grade(row["answer"], challenge(c)[2]), "grade mismatch"
        )
        (folder / f"{i}.json").write_text(json.dumps(row, indent=2) + "\n")
        print(name, i, row["outcome"], row["metrics"]["status"], flush=True)
        if not row["accounted"]:
            break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    validate()
    if args.live:
        require(
            json.loads((OUT / "extension/plan.json").read_text()) == plan(),
            "plan drift",
        )
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(run, NAMES))
    else:
        print(json.dumps(plan(), indent=2))
